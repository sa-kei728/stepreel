import pytest

from stepreel import analysis, cli, demo, director, project, render


@pytest.fixture(scope="session")
def footage(tmp_path_factory):
    """Footage of the invented game, in half of the size."""
    folder = tmp_path_factory.mktemp("demo")
    length = demo.make(folder, 0.5)
    (folder / "project.toml").write_text(cli.DEMO.format(language="ja", length=length), encoding="utf-8")
    return folder


@pytest.fixture(scope="session")
def settings(footage):
    return project.load(footage)


@pytest.fixture(scope="session")
def studied(settings):
    return analysis.analyze(settings)


@pytest.fixture(scope="session")
def plan(settings, studied):
    return director.direct(settings, studied, report=lambda text: None)


@pytest.fixture(scope="session")
def video(settings, studied, plan):
    return render.render(settings, plan, studied, preview=False, report=lambda text: None)
