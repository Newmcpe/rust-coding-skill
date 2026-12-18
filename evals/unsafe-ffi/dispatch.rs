//! A single-thread event-loop model for a retained callback. Each event owns
//! its context from admission through cancellation or delivery. This requires
//! cooperation from the dispatcher. It cannot be added retroactively when
//! a foreign dispatcher stores an unowned pointer and offers no drain.

use std::rc::Rc;

/// Only the event-loop owner admits work. Dropping this object stops admission.
pub struct Registration<T> {
    active: Option<Rc<T>>,
}

/// A reservation made before an event becomes visible to the queue.
pub struct Pending<T>(Rc<T>);

impl<T> Registration<T> {
    pub fn new(context: T) -> Self {
        Self {
            active: Some(Rc::new(context)),
        }
    }

    pub fn reserve(&self) -> Option<Pending<T>> {
        self.active.as_ref().map(|state| Pending(Rc::clone(state)))
    }

    /// Stop accepting work without waiting for the event loop to advance.
    /// Existing reservations still own their context.
    pub fn stop(&mut self) {
        self.active = None;
    }
}

impl<T> Pending<T> {
    /// Consuming the reservation prevents a second delivery. Dropping it
    /// without calling deliver models cancellation before dispatch.
    pub fn deliver<R>(self, visit: impl FnOnce(&T) -> R) -> R {
        visit(self.0.as_ref())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::Cell;

    struct Context<'a>(&'a Cell<usize>);

    impl Drop for Context<'_> {
        fn drop(&mut self) {
            self.0.set(self.0.get() + 1);
        }
    }

    #[test]
    fn stop_defers_cleanup_until_the_final_queued_event() {
        let drops = Cell::new(0);
        let mut subscription = Registration::new(Context(&drops));
        let queued = subscription.reserve().unwrap();
        let cancelled = subscription.reserve().unwrap();
        subscription.stop();
        assert!(subscription.reserve().is_none());
        drop(subscription);
        drop(cancelled);
        assert_eq!(drops.get(), 0);
        queued.deliver(|context| assert_eq!(context.0.get(), 0));
        assert_eq!(drops.get(), 1);
    }

    #[test]
    fn callback_can_stop_submissions_without_waiting_for_itself() {
        let drops = Cell::new(0);
        let mut subscription = Registration::new(Context(&drops));
        let running = subscription.reserve().unwrap();
        running.deliver(|context| {
            subscription.stop();
            assert!(subscription.reserve().is_none());
            assert_eq!(context.0.get(), 0);
        });
        assert_eq!(drops.get(), 1);
        subscription.stop();
        assert_eq!(drops.get(), 1);
    }
}
