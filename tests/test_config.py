"""Config precedence, coercion and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from shortsmith.config import Config


def test_defaults_are_brand_neutral():
    config = Config.load(env={})

    assert config.watermark.text == ""
    assert config.watermark.enabled is False
    assert config.providers.pexels_api_key == ""
    assert config.providers.fallback_keywords == []
    assert config.video.size == (1080, 1920)


def test_toml_file_overrides_defaults(tmp_path):
    path = tmp_path / "shortsmith.toml"
    path.write_text(
        """
        [video]
        fps = 60

        [watermark]
        text = "@someone"
        """,
        encoding="utf-8",
    )

    config = Config.load(path, env={})

    assert config.video.fps == 60
    assert config.watermark.text == "@someone"
    assert config.watermark.enabled is True
    # Untouched keys keep their defaults.
    assert config.video.width == 1080


def test_yaml_file_is_supported(tmp_path):
    pytest.importorskip("yaml")
    path = tmp_path / "shortsmith.yaml"
    path.write_text("video:\n  fps: 24\ncaptions:\n  font_size: 70\n", encoding="utf-8")

    config = Config.load(path, env={})

    assert config.video.fps == 24
    assert config.captions.font_size == 70


def test_env_beats_the_config_file(tmp_path):
    path = tmp_path / "shortsmith.toml"
    path.write_text("[video]\nfps = 60\n", encoding="utf-8")

    config = Config.load(path, env={"SHORTSMITH_VIDEO_FPS": "24"})

    assert config.video.fps == 24


def test_env_coerces_scalars_and_lists():
    config = Config.load(
        env={
            "SHORTSMITH_PROVIDERS_PEXELS_API_KEY": "secret",
            "SHORTSMITH_PROVIDERS_ORDER": "pexels,local",
            "SHORTSMITH_CAPTIONS_ENABLED": "false",
            "SHORTSMITH_VIDEO_MIN_SEGMENT": "2.5",
        }
    )

    assert config.providers.pexels_api_key == "secret"
    assert config.providers.order == ["pexels", "local"]
    assert config.captions.enabled is False
    assert config.video.min_segment == 2.5


def test_colours_accept_rgb_and_rgba():
    config = Config.load(
        env={},
        overrides={"captions": {"color": [10, 20, 30], "highlight_color": [1, 2, 3, 128]}},
    )

    assert config.captions.color == (10, 20, 30, 255)
    assert config.captions.highlight_color == (1, 2, 3, 128)


def test_colour_from_env_string():
    config = Config.load(env={"SHORTSMITH_CAPTIONS_STROKE_COLOR": "5,6,7"})
    assert config.captions.stroke_color == (5, 6, 7, 255)


def test_bad_colour_is_rejected():
    with pytest.raises(ValueError, match="colour"):
        Config.load(env={}, overrides={"captions": {"color": [1, 2]}})


def test_optional_field_accepts_none():
    assert (
        Config.load(
            env={}, overrides={"transcription": {"language": "none"}}
        ).transcription.language
        is None
    )
    assert (
        Config.load(env={}, overrides={"transcription": {"language": "en"}}).transcription.language
        == "en"
    )


def test_unknown_key_is_a_clear_error():
    with pytest.raises(ValueError, match="unknown config key"):
        Config.load(env={}, overrides={"video": {"framerate": 30}})


def test_unknown_section_is_a_clear_error():
    with pytest.raises(ValueError, match="unknown config key"):
        Config.load(env={}, overrides={"nonsense": {"a": 1}})


def test_scalar_where_a_table_is_expected_is_rejected():
    with pytest.raises(ValueError, match="must be a table"):
        Config.load(env={}, overrides={"video": 30})


def test_missing_config_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        Config.load(tmp_path / "nope.toml", env={})


def test_unsupported_extension_raises(tmp_path):
    path = tmp_path / "config.ini"
    path.write_text("[video]\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported config format"):
        Config.load(path, env={})


def test_to_dict_round_trips_into_load():
    original = Config.load(env={}, overrides={"video": {"fps": 48}, "watermark": {"text": "@x"}})
    rebuilt = Config.load(env={}, overrides=original.to_dict())

    assert rebuilt.to_dict() == original.to_dict()


def test_paths_are_expanded():
    config = Config.load(env={}, overrides={"paths": {"output_dir": "~/renders"}})
    assert "~" not in str(config.paths.resolved()["output_dir"])


def test_the_starter_config_is_valid(tmp_path, monkeypatch):
    """`shortsmith init` is the first thing anyone runs — it must produce a
    config that loads. A typo in the template would break the very first step.
    """
    from shortsmith.cli import main

    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0

    config = Config.load(tmp_path / "shortsmith.toml", env={})
    assert config.video.size == (1080, 1920)


def test_init_refuses_to_clobber_without_force(tmp_path, monkeypatch):
    from shortsmith.cli import main

    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    assert main(["init"]) == 1
    assert main(["init", "--force"]) == 0


def test_shipped_example_configs_are_valid():
    """Examples are documentation people copy — keep them loadable."""
    root = Path(__file__).resolve().parents[1]
    examples = sorted(root.glob("examples/**/*.toml"))

    assert examples, "expected at least one example config"
    for path in examples:
        Config.load(path, env={})
