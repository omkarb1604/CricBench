import unittest
from pipelines.players.bowling import classify


class Bowling(unittest.TestCase):
    def test_reviewed_ids(self):
        for pid in ("bd77eb62","fb2d1dda","271f83cd","85ec8e33","d2c2b2d5","1747ea18","9e707e02"):
            self.assertEqual(classify(pid,None,"Right-arm medium")[1:4],
                             ("Right","spin","Right Arm Off Spin"))
        for pid in ("7d3937ed","26989d80","56b93d46","556302a7"):
            self.assertEqual(classify(pid,None,"Right-arm offbreak")[1:4],
                             ("Right","pace","Right Arm Medium"))
        self.assertEqual(classify("fa433be6",None,"Right-arm medium-fast / Legbreak")[1:4],
                         ("Right","spin","Right Arm Leg Spin"))
        self.assertEqual(classify("df962d7e", None, None)[2],"unknown")

    def test_combined_profiles(self):
        for style,expected in [
            ("Right-arm offbreak / Legbreak",("Right","spin",None)),
            ("Right-arm offbreak / Slow left-arm orthodox",("Both","spin",None)),
            ("Left-arm fast / Left-arm wrist-spin",("Left","mixed",None)),
            ("Left-arm medium-fast",("Left","pace","Left Arm Medium Fast")),
            ("Legbreak / Legbreak googly",("Right","spin","Right Arm Leg Spin")),
            ("Right-arm slow",("Right","unknown",None)),
            ("Unknown label",(None,"unknown",None))]:
            self.assertEqual(classify("x", "Right" if style=="Right-arm slow" else None, style)[1:4], expected)
