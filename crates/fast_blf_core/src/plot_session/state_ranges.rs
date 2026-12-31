//! Match raw table columns or session signals, without retaining strings in plot buffers.
use super::SessionInner;
use crate::error::CoreError;
use crate::external_table::{
    clean_cell, is_comment_or_empty_row, sha256_hex, visit_external_rows, CleaningConfig,
    TimeColumn,
};
use serde::Deserialize;
use std::collections::BTreeMap;

#[derive(Deserialize)]
struct Query {
    conditions: Vec<Term>,
    #[serde(default)]
    any: bool,
    #[serde(default)]
    min_duration: f64,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Term {
    Group(Group),
    Leaf(Condition),
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Group {
    conditions: Vec<Term>,
    #[serde(default)]
    any: bool,
}

// Each predicate owns a bit, even when several predicates read the same signal.
// Keep the expression separate from the input scans so a table is only read once.
enum Expr {
    Leaf(u32),
    Group { any: bool, children: Vec<Expr> },
}

impl Expr {
    fn compile<'a>(
        terms: &'a [Term],
        any: bool,
        depth: usize,
        leaves: &mut Vec<&'a Condition>,
    ) -> Result<Self, CoreError> {
        if depth > 2 {
            return Err(CoreError::bad_config("条件组最多嵌套 2 层（含最外层）"));
        }
        if terms.is_empty() {
            return Err(CoreError::bad_config("每个条件组至少需要一个条件"));
        }
        let mut children = Vec::new();
        for term in terms {
            children.push(match term {
                Term::Group(g) => Self::compile(&g.conditions, g.any, depth + 1, leaves)?,
                Term::Leaf(c) => {
                    if leaves.len() >= u32::BITS as usize {
                        return Err(CoreError::bad_config("各组总计最多 32 个条件"));
                    }
                    let bit = 1u32 << leaves.len();
                    leaves.push(c);
                    Self::Leaf(bit)
                }
            });
        }
        Ok(Self::Group { any, children })
    }

    fn matches(&self, active: u32) -> bool {
        match self {
            Self::Leaf(bit) => active & bit != 0,
            Self::Group {
                any: true,
                children,
            } => children.iter().any(|c| c.matches(active)),
            Self::Group {
                any: false,
                children,
            } => children.iter().all(|c| c.matches(active)),
        }
    }
}

#[derive(Deserialize)]
struct Condition {
    #[serde(flatten)]
    source: Source,
    op: Operator,
    value: serde_json::Value,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Source {
    Column { source_id: String, index: usize },
    Signal { key: String },
}

#[derive(Clone, Copy, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Operator {
    Eq,
    Ne,
    Gt,
    Ge,
    Lt,
    Le,
    In,
    NotIn,
    Empty,
    NotEmpty,
}

impl Operator {
    fn compare<T: PartialOrd>(self, a: T, b: T) -> bool {
        match self {
            Self::Eq => a == b,
            Self::Ne => a != b,
            Self::Gt => a > b,
            Self::Ge => a >= b,
            Self::Lt => a < b,
            Self::Le => a <= b,
            Self::In | Self::NotIn | Self::Empty | Self::NotEmpty => false,
        }
    }
}

impl Condition {
    fn validate(&self) -> Result<(), CoreError> {
        let valid = match self.op {
            Operator::Empty | Operator::NotEmpty => self.value.is_null(),
            Operator::In | Operator::NotIn => self.value.as_array().is_some_and(|values| {
                !values.is_empty()
                    && values
                        .iter()
                        .all(|v| v.as_str().is_some_and(|s| !s.is_empty()))
            }),
            Operator::Eq | Operator::Ne => {
                self.value.is_number()
                    || self.value.is_boolean()
                    || self.value.as_str().is_some_and(|s| !s.is_empty())
            }
            _ => self.value.is_number(),
        };
        if valid {
            Ok(())
        } else {
            Err(CoreError::bad_config("条件值与操作符不匹配"))
        }
    }

    fn matches_number(&self, v: f64) -> bool {
        if matches!(self.op, Operator::Empty | Operator::NotEmpty) {
            return v.is_finite() == matches!(self.op, Operator::NotEmpty);
        }
        if !v.is_finite() {
            return false;
        }
        if let Some(b) = self.value.as_bool() {
            return (v == 0.0 || v == 1.0) && self.op.compare(v == 1.0, b);
        }
        self.value.as_f64().is_some_and(|n| self.op.compare(v, n))
    }

    fn matches_cell(&self, text: &str) -> bool {
        if text.is_empty() {
            return matches!(self.op, Operator::Empty);
        }
        match self.op {
            Operator::Empty => return false,
            Operator::NotEmpty => return true,
            Operator::In | Operator::NotIn => {
                let found = self
                    .value
                    .as_array()
                    .is_some_and(|a| a.iter().any(|v| v == text));
                return found == matches!(self.op, Operator::In);
            }
            _ => {}
        }
        if let Some(expected) = self.value.as_str() {
            return self.op.compare(text, expected);
        }
        if self.value.is_boolean() {
            if text.eq_ignore_ascii_case("true") || text == "真" {
                return self.matches_number(1.0);
            }
            if text.eq_ignore_ascii_case("false") || text == "假" {
                return self.matches_number(0.0);
            }
        }
        text.parse::<f64>().is_ok_and(|v| self.matches_number(v))
    }
}

// Last sample wins at duplicate timestamps. Hold only to the next sample,
// never extrapolate a state past the end of its own recording.
fn transitions(mut points: Vec<(f64, bool)>, events: &mut Vec<(f64, u32)>, bit: u32) {
    points.retain(|(time, _)| time.is_finite());
    points.sort_by(|a, b| a.0.total_cmp(&b.0));
    let mut active = false;
    for (i, &(t, yes)) in points.iter().enumerate() {
        if points.get(i + 1).is_some_and(|p| p.0 == t) {
            continue;
        }
        let next = yes && i + 1 < points.len();
        if active != next {
            events.push((t, bit));
            active = next;
        }
    }
}

impl SessionInner {
    fn visit_state_table(
        &self,
        id: &str,
        mut visit: impl FnMut(f64, &[String], &CleaningConfig),
    ) -> Result<(), CoreError> {
        let (table, offset, hash) = {
            let state = self.lock_state();
            let src = state
                .external_sources
                .get(id)
                .ok_or_else(|| CoreError::bad_config("请先加载外部数据源"))?;
            let table = src
                .table
                .clone()
                .ok_or_else(|| CoreError::bad_config("合并表请使用已加载的数值信号"))?;
            (table, src.time_offset_s, src.file_sha256.clone())
        };
        let spec = &table.spec;
        let bytes = std::fs::read(&spec.path).map_err(|e| CoreError::blf_open(e.to_string()))?;
        if sha256_hex(&bytes) != hash {
            return Err(CoreError::bad_config("外部文件已变化，请先重新加载再标注"));
        }
        let start = spec.data_start_row.unwrap_or(spec.header_row + 1);
        let mut time_column = TimeColumn::default();
        visit_external_rows(spec, &bytes, |idx, row, date1904| {
            if idx == spec.header_row {
                if let Some(name) = row.get(spec.time_col_index) {
                    time_column.header(name);
                }
            }
            if idx < start || is_comment_or_empty_row(&row, &spec.cleaning) {
                return;
            }
            let Some(time) = row.get(spec.time_col_index) else {
                return;
            };
            let date = spec
                .date_col_index
                .and_then(|i| row.get(i).map(String::as_str));
            let Some((ts, _)) = time_column.parse(
                time,
                date,
                &spec.time_format,
                date1904,
                spec.timezone_offset_s,
                &spec.cleaning,
            ) else {
                return;
            };
            visit(ts + table.shift + offset, &row, &spec.cleaning);
        })?;
        Ok(())
    }

    // Suggestions only. Matching always visits the entire table.
    pub(super) fn state_values_impl(
        &self,
        id: &str,
        index: usize,
    ) -> Result<Vec<String>, CoreError> {
        let mut values = std::collections::BTreeSet::new();
        self.visit_state_table(id, |_, row, cleaning| {
            if values.len() < 256 {
                if let Some(cell) = row.get(index) {
                    let v = clean_cell(cell, cleaning);
                    if !v.is_empty() && v.len() <= 512 {
                        values.insert(v);
                    }
                }
            }
        })?;
        Ok(values.into_iter().collect())
    }

    pub(super) fn state_ranges_impl(&self, json: &str) -> Result<Vec<(f64, f64)>, CoreError> {
        let q: Query = serde_json::from_str(json)
            .map_err(|e| CoreError::bad_config(format!("标注条件无效：{e}")))?;
        if q.min_duration < 0.0 {
            return Err(CoreError::bad_config("最短持续时间不能为负"));
        }
        let mut leaves = Vec::new();
        let expr = Expr::compile(&q.conditions, q.any, 1, &mut leaves)?;
        let mut tables: BTreeMap<&str, Vec<(usize, &Condition, u32)>> = BTreeMap::new();
        let mut keys = Vec::new();
        for (idx, &c) in leaves.iter().enumerate() {
            c.validate()?;
            match &c.source {
                Source::Column { source_id, index } => {
                    tables
                        .entry(source_id)
                        .or_default()
                        .push((*index, c, 1u32 << idx))
                }
                Source::Signal { key } => keys.push(key.clone()),
            }
        }
        keys.sort();
        keys.dedup();
        let (signals, metas, origin, _, _) = self.load_v2_streams_and_metas(&keys)?;
        let mut events = Vec::new();
        for (idx, &c) in leaves.iter().enumerate() {
            let Source::Signal { key } = &c.source else {
                continue;
            };
            let codes = if c.value.is_string() || c.value.is_array() {
                let meta = metas
                    .get(key)
                    .ok_or_else(|| CoreError::bad_config("该信号没有文本枚举"))?;
                let labels = c
                    .value
                    .as_array()
                    .map(Vec::as_slice)
                    .unwrap_or(std::slice::from_ref(&c.value));
                let raw = labels
                    .iter()
                    .map(|label| meta.resolve_unique_raw_code(label.as_str().unwrap_or_default()))
                    .collect::<Result<Vec<_>, _>>()?;
                Some((meta, raw))
            } else {
                None
            };
            let points = signals[key]
                .iter()
                .map(|&(t, v)| {
                    let yes = match &codes {
                        Some((meta, raw)) => meta.phys_to_known_raw(v).is_some_and(|r| {
                            raw.contains(&r) == matches!(c.op, Operator::Eq | Operator::In)
                        }),
                        None => c.matches_number(v),
                    };
                    (t, yes)
                })
                .collect();
            transitions(points, &mut events, 1u32 << idx);
        }
        for (id, conditions) in tables {
            let mut columns = vec![Vec::new(); conditions.len()];
            self.visit_state_table(id, |time, row, cleaning| {
                for ((index, c, _), points) in conditions.iter().zip(&mut columns) {
                    let value = row
                        .get(*index)
                        .map(|v| clean_cell(v, cleaning))
                        .unwrap_or_default();
                    points.push((time, c.matches_cell(&value)));
                }
            })?;
            for ((_, _, bit), points) in conditions.into_iter().zip(columns) {
                transitions(points, &mut events, bit);
            }
        }
        // Apply all changes at a given instant together, so adjacent matches coalesce.
        events.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
        let mut active = 0u32;
        let mut matched = false;
        let mut result = Vec::new();
        let mut start = 0.0;
        let mut i = 0;
        while i < events.len() {
            let t = events[i].0;
            let before = matched;
            while i < events.len() && events[i].0 == t {
                active ^= events[i].1;
                i += 1;
            }
            matched = expr.matches(active);
            if !before && matched {
                start = t;
            } else if before && !matched && t - start >= q.min_duration {
                result.push((start - origin, t - origin));
                if result.len() > 2000 {
                    return Err(CoreError::bad_config(
                        "超过 2000 个区间，请增加最短持续时间或收紧条件",
                    ));
                }
            }
        }
        Ok(result)
    }
}
