import unittest
from desktop.loading_ui import JobTracker

class LoadingTests(unittest.TestCase):
    def test_multiple_screens(self):
        tracker=JobTracker();editor=object();collection=object()
        a=tracker.begin("Ricerca carte",editor)
        b=tracker.begin("Importazione CSV",collection)
        self.assertIn("altre operazioni",tracker.message())
        self.assertEqual(tracker.message(editor),"Ricerca carte")
        tracker.update(a,"Risoluzione 75/100")
        self.assertEqual(tracker.message(editor),"Risoluzione 75/100")
        tracker.finish(b)
        self.assertEqual(tracker.message(),"Risoluzione 75/100")
        self.assertEqual(tracker.message(collection),"")
        tracker.finish(a)
        self.assertEqual(tracker.message(),"")
    def test_stale_progress_ignored(self):
        tracker=JobTracker();j=tracker.begin("Caricamento")
        tracker.finish(j);tracker.update(j,"obsoleta")
        self.assertEqual(tracker.active(),[])
    def test_same_scope_concurrent(self):
        tracker=JobTracker();scope=object()
        a=tracker.begin("Ricerca",scope);b=tracker.begin("Tag",scope)
        self.assertIn("+1",tracker.message(scope))
        tracker.finish(a)
        self.assertEqual(tracker.message(scope),"Tag")
        tracker.finish(b)
        self.assertFalse(tracker.active(scope))
