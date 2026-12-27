use pyo3::prelude::*;
use std::collections::{HashMap, HashSet};

#[pyclass]
#[derive(Default)]
pub struct InMemoryOrderStore {
    rows: HashMap<u64, (String, Py<PyAny>)>,
    by_status: HashMap<String, HashSet<u64>>,
}

#[pymethods]
impl InMemoryOrderStore {
    #[new]
    fn new() -> Self {
        Self::default()
    }

    fn put(&mut self, id: u64, status: String, order: Py<PyAny>) {
        if let Some((previous, row)) = self.rows.get_mut(&id) {
            if *previous == status {
                *row = order;
                return;
            }
            if let Some(ids) = self.by_status.get_mut(previous) {
                ids.remove(&id);
            }
        }
        self.by_status.entry(status.clone()).or_default().insert(id);
        self.rows.insert(id, (status, order));
    }

    fn get(&self, py: Python<'_>, id: u64) -> Option<Py<PyAny>> {
        self.rows.get(&id).map(|(_, order)| order.clone_ref(py))
    }

    fn remove(&mut self, id: u64) -> bool {
        let Some((status, _)) = self.rows.remove(&id) else {
            return false;
        };
        if let Some(ids) = self.by_status.get_mut(&status) {
            ids.remove(&id);
        }
        true
    }

    #[pyo3(signature = (status=None))]
    fn count(&self, status: Option<&str>) -> usize {
        match status {
            Some(status) => self.by_status.get(status).map_or(0, HashSet::len),
            None => self.rows.len(),
        }
    }

    #[pyo3(signature = (status=None))]
    fn select(&self, py: Python<'_>, status: Option<&str>) -> Vec<Py<PyAny>> {
        if let Some(status) = status {
            return self
                .by_status
                .get(status)
                .into_iter()
                .flatten()
                .map(|id| self.rows[id].1.clone_ref(py))
                .collect();
        }
        self.rows
            .values()
            .map(|(_, order)| order.clone_ref(py))
            .collect()
    }
}
