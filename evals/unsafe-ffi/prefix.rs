//! Teaching example for fixed inline storage. Prefer a standard collection
//! unless a fixed-capacity, allocation-free representation is a requirement.
use std::mem::MaybeUninit;

/// Invariant: len <= N. Only the prefix 0..len contains live, owned Ts.
/// The remaining slots may contain stale bits and must never be read as T.
pub struct Prefix<T, const N: usize> {
    slots: [MaybeUninit<T>; N],
    len: usize,
}

impl<T, const N: usize> Default for Prefix<T, N> {
    fn default() -> Self {
        Self {
            slots: std::array::from_fn(|_| MaybeUninit::uninit()),
            len: 0,
        }
    }
}

impl<T, const N: usize> Prefix<T, N> {
    /// Returns the original value unchanged if all slots are occupied.
    pub fn push(&mut self, value: T) -> Result<(), T> {
        let Some(slot) = self.slots.get_mut(self.len) else {
            return Err(value);
        };
        slot.write(value);
        // No callback can run between initializing the slot and publishing it.
        // A successful get_mut means len < N, so the increment fits.
        self.len += 1;
        Ok(())
    }

    pub fn pop(&mut self) -> Option<T> {
        self.len = self.len.checked_sub(1)?;
        // SAFETY: this was the last live slot. The count was reduced first,
        // so no later view or drop will use the transferred value again.
        Some(unsafe { self.slots[self.len].assume_init_read() })
    }

    pub fn as_slice(&self) -> &[T] {
        // SAFETY: the array gives one aligned, non-null base even for N=0
        // or a zero-sized T. MaybeUninit<T> matches T's size and alignment.
        // The entire prefix fits in this array and contains only initialized
        // elements. The borrow of self prevents concurrent structural changes.
        unsafe { std::slice::from_raw_parts(self.slots.as_ptr().cast::<T>(), self.len) }
    }
}

impl<T, const N: usize> Drop for Prefix<T, N> {
    fn drop(&mut self) {
        while let Some(item) = self.pop() {
            drop(item);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;

    struct Counted<'a>(&'a Cell<usize>);

    impl Drop for Counted<'_> {
        fn drop(&mut self) {
            self.0.set(self.0.get() + 1);
        }
    }

    #[test]
    fn zero_capacity_returns_input() {
        let mut a = Prefix::<String, 0>::default();
        assert_eq!(a.push(String::from("a")).unwrap_err(), "a");
        assert!(a.as_slice().is_empty());
        assert_eq!(a.pop(), None);
    }

    #[test]
    fn zero_sized_elements_have_a_logical_count() {
        let mut a = Prefix::<(), 2>::default();
        assert_eq!(a.push(()), Ok(()));
        assert_eq!(a.push(()), Ok(()));
        assert_eq!(a.push(()), Err(()));
        assert_eq!(a.as_slice().len(), 2);
        assert_eq!(a.pop(), Some(()));
        assert_eq!(a.as_slice().len(), 1);
    }

    #[test]
    fn initialized_values_move_once() {
        let drops = Cell::new(0);
        {
            let mut a = Prefix::<Counted<'_>, 2>::default();
            assert!(a.push(Counted(&drops)).is_ok());
            assert!(a.push(Counted(&drops)).is_ok());
            let removed = a.pop().unwrap();
            assert_eq!(a.as_slice().len(), 1);
            assert!(a.push(Counted(&drops)).is_ok());
            assert_eq!(drops.get(), 0);
            drop(removed);
            assert_eq!(drops.get(), 1);
        }
        assert_eq!(drops.get(), 3);
    }

    #[test]
    fn compare_with_safe_model() {
        let mut fixed = Prefix::<u16, 3>::default();
        let mut model = Vec::new();
        for n in 0..50_u16 {
            if n % 3 == 2 {
                assert_eq!(fixed.pop(), model.pop());
            } else if model.len() < 3 {
                assert_eq!(fixed.push(n), Ok(()));
                model.push(n);
            } else {
                assert_eq!(fixed.push(n), Err(n));
            }
            assert_eq!(fixed.as_slice(), model.as_slice());
        }
    }

    #[cfg(panic = "unwind")]
    #[test]
    fn unwinding_drops_only_the_live_prefix() {
        let drops = Cell::new(0);
        // The only captured state is a test counter. The container unwinds
        // inside this closure and the counter is inspected only afterward.
        let caught = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let mut a = Prefix::<Counted<'_>, 4>::default();
            assert!(a.push(Counted(&drops)).is_ok());
            assert!(a.push(Counted(&drops)).is_ok());
            panic!("test early exit");
        }));
        assert!(caught.is_err());
        assert_eq!(drops.get(), 2);
    }
}
