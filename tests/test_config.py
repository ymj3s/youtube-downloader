from app.config import Settings, load_settings, save_settings


def test_roundtrip(tmp_path):
    path = tmp_path / "cfg.json"
    save_settings(Settings(output_dir="D:/영상", mode="audio", quality="720p", audio_format="m4a"), path)
    s = load_settings(path)
    assert s == Settings(output_dir="D:/영상", mode="audio", quality="720p", audio_format="m4a")


def test_missing_or_broken_file_gives_defaults(tmp_path):
    assert load_settings(tmp_path / "none.json") == Settings()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_settings(bad) == Settings()


def test_unknown_and_wrong_type_keys_ignored(tmp_path):
    path = tmp_path / "cfg.json"
    path.write_text('{"mode": "audio", "quality": 720, "extra": "x"}', encoding="utf-8")
    s = load_settings(path)
    assert s.mode == "audio" and s.quality == "best"
