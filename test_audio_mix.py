import unittest

import numpy as np

from audio_mix import mix_audio


class MixAudioTests(unittest.TestCase):
    def test_levels_and_shorter_source_silence(self):
        audio, rate, normalized = mix_audio(np.full(4, .4), 8000,
                                           np.full(2, .2), 8000, .5, 1)
        np.testing.assert_allclose(audio, [.4, .4, .2, .2])
        self.assertEqual(rate, 8000)
        self.assertFalse(normalized)

    def test_mono_broadcasts_to_stereo(self):
        audio, _, _ = mix_audio(np.array([.2, .4]), 8000,
                                np.array([[.1, -.1], [.2, -.2]]), 8000, 1, 1)
        np.testing.assert_allclose(audio, [[.3, .1], [.6, .2]])

    def test_resampling_preserves_tone_and_duration(self):
        source = np.sin(2 * np.pi * 440 * np.arange(8000) / 8000) * .5
        audio, rate, _ = mix_audio(source, 8000, np.zeros(16000), 16000, 1, 0)
        self.assertEqual((len(audio), rate), (16000, 16000))
        peak = np.argmax(np.abs(np.fft.rfft(audio)))
        self.assertEqual(peak, 440)

    def test_peak_normalization_preserves_balance(self):
        audio, _, normalized = mix_audio(np.array([1., .5]), 8000,
                                         np.array([1., .5]), 8000, 1, 1)
        np.testing.assert_allclose(audio, [1, .5])
        self.assertTrue(normalized)

    def test_muting_both_produces_finite_silence(self):
        audio, _, normalized = mix_audio(np.ones(4), 8000, np.ones(2), 8000, 0, 0)
        np.testing.assert_array_equal(audio, np.zeros(4))
        self.assertFalse(normalized)

    def test_rejects_invalid_gains_and_channel_mismatch(self):
        for gain in (float("nan"), -1, 3):
            with self.assertRaises(ValueError):
                mix_audio(np.ones(2), 8000, np.ones(2), 8000, gain, 1)
        with self.assertRaises(ValueError):
            mix_audio(np.zeros((10, 2)), 8000, np.zeros((10, 3)), 8000)


if __name__ == "__main__":
    unittest.main()
