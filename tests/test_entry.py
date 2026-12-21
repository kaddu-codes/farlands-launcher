from farlands import __version__
from farlands.__main__ import main


def test_version(capsys):
    assert main(["--version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_no_ui_yet_is_reported_honestly(capsys):
    assert main([]) == 1
    assert "not implemented" in capsys.readouterr().err
