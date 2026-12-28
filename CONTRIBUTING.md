# Contributing to Ome Song & lamellar-pack-omesong

Thank you for contributing to the open-source Ome Song ecosystem!

## Hard Engineering Standards
1. **Strict Meta MMS_FA 300M Alignment**: All forced alignment must use Meta MMS_FA 300M CTC Viterbi (`torchaudio.pipelines.MMS_FA`) with zero ASR/Whisper hallucination.
2. **Honest Real-Ear Metrics**: Never inflate audio 0243 concordance using post-refined MIDI pitch tracks.
3. **Pure FFmpeg Tail Fade**: Never use generative AI repaint on song endings (`KL06` / `KL07`).
4. **Zero Leakage Gate**: Run the sanitization audit and unit tests before every PR:
   ```bash
   python scripts/audit_oss_sanitization.py .
   pytest -v
   ```

## License
All contributions are licensed under Apache-2.0.
