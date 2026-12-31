//! A condition mask is local to a view request. All intervals are [start,end).
//! Split the query before aggregation, including sub-pixel gaps and short pulses.
use super::{lower_bound_time_in, CoarseTimeIndex};
use crate::error::CoreError;
use std::fs::File;

pub(super) type Interval = (f64, f64);

pub(super) fn validate(ranges: &[Interval]) -> Result<(), CoreError> {
    if ranges.len() > 2000
        || ranges
            .iter()
            .any(|&(a, b)| !a.is_finite() || !b.is_finite() || a >= b)
        || ranges.windows(2).any(|p| p[0].1 > p[1].0)
    {
        return Err(CoreError::bad_config(
            "绘图筛选需要按时间排序且互不重叠的有效区间，最多 2000 段",
        ));
    }
    Ok(())
}

pub(super) fn interval_at(ranges: &[Interval], t: f64) -> Option<usize> {
    let idx = ranges.partition_point(|&(_, end)| end <= t);
    ranges.get(idx).and_then(|&(a, _)| (a <= t).then_some(idx))
}

pub(super) fn bins(
    ranges: &[Interval],
    origin: f64,
    lo: f64,
    hi: f64,
    width: usize,
) -> Vec<Interval> {
    let mut result = Vec::new();
    for &(start, end) in ranges {
        let a = (start + origin).max(lo);
        let limit = (end + origin).min(hi.next_up());
        if limit <= a {
            continue;
        }
        let span = (limit.min(hi) - a).max(0.);
        let count = ((span / (hi - lo) * width as f64).ceil() as usize).clamp(1, width);
        let mut from = a;
        for i in 1..=count {
            let to = if i == count {
                limit
            } else {
                a + span * i as f64 / count as f64
            };
            if to > from {
                result.push((from, to))
            }
            from = to;
        }
    }
    result
}

// Use contiguous bins' common boundary only once and keep the sparse disk index.
pub(super) fn frame_bounds(
    file: &File,
    stride: usize,
    frames: u64,
    coarse: Option<&CoarseTimeIndex>,
    bins: &[Interval],
) -> Result<Vec<u64>, CoreError> {
    let mut indices = Vec::with_capacity(2 * bins.len());
    let mut cursor = 0;
    let mut prev = f64::NEG_INFINITY;
    for &(a, b) in bins {
        for edge in [a, b] {
            if edge != prev {
                let (lo, hi) = coarse
                    .map(|c| c.narrow_lower(edge, cursor, frames))
                    .unwrap_or((cursor, frames));
                cursor = lower_bound_time_in(file, stride, lo, hi, edge)?;
                prev = edge;
            }
            indices.push(cursor);
        }
    }
    Ok(indices)
}
