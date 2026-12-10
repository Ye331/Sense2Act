import struct
import unittest
from media_reference_review import waveform

class WaveformTest(unittest.TestCase):
    def test_missing_and_silent_audio_are_distinct(self):
        self.assertIsNone(waveform(None))
        result=waveform(b'\0\0'*8000)
        self.assertEqual(result['duration_seconds'],1)
        self.assertTrue(all(value==0 for value in result['peaks']))
        self.assertLessEqual(len(result['peaks']),300)
    def test_peak_and_duration_come_from_samples(self):
        result=waveform(struct.pack('<4h',0,-32768,16384,0),2)
        self.assertEqual(result['peaks'],[1,0.5])
        self.assertEqual(result['duration_seconds'],4/8000)

if __name__=='__main__':unittest.main()
