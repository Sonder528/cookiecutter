"""Tests for preview mode functionality.

Tests verify that preview mode:
1. Does NOT create any files or directories
2. Returns a stable, JSON-serializable data structure
3. Contains all expected information (context, directories, files)
4. Works correctly with various template scenarios
"""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from cookiecutter import generate, main
from cookiecutter.cli import main as cli_main


class TestPreviewFiles:
    """Tests for preview_files function."""

    def test_preview_files_basic(self, tmp_path) -> None:
        """Verify preview_files returns correct structure without creating files."""
        preview = generate.preview_files(
            context={'cookiecutter': {'food': 'pizzä'}},
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        assert 'context' in preview
        assert 'project_dir' in preview
        assert 'directories' in preview
        assert 'files' in preview

        assert preview['context']['cookiecutter']['food'] == 'pizzä'

        expected_project_dir = str(Path(tmp_path, 'inputpizzä').absolute())
        assert preview['project_dir'] == expected_project_dir

        assert expected_project_dir in preview['directories']

        assert len(preview['files']) > 0
        for f in preview['files']:
            assert 'source' in f
            assert 'destination' in f
            assert 'is_binary' in f
            assert 'is_copy_only' in f

        assert not Path(tmp_path, 'inputpizzä').exists()

    def test_preview_files_returns_json_serializable(self, tmp_path) -> None:
        """Verify preview result can be serialized to JSON."""
        preview = generate.preview_files(
            context={'cookiecutter': {'food': 'pizza'}},
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        json_str = json.dumps(preview, indent=2, sort_keys=True, ensure_ascii=False)
        assert json_str is not None

        parsed = json.loads(json_str)
        assert parsed['context']['cookiecutter']['food'] == 'pizza'

    def test_preview_files_with_rendered_content(self, tmp_path) -> None:
        """Verify text files have rendered content in preview."""
        preview = generate.preview_files(
            context={'cookiecutter': {'food': 'pizzä'}},
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        simple_txt = None
        for f in preview['files']:
            if f['source'].endswith('simple.txt'):
                simple_txt = f
                break

        assert simple_txt is not None
        assert simple_txt['is_binary'] is False
        assert simple_txt['is_copy_only'] is False
        assert 'content' in simple_txt
        assert 'I eat pizzä' in simple_txt['content']

    def test_preview_files_does_not_create_anything(self, tmp_path) -> None:
        """Verify preview mode does not create any files or directories."""
        original_files = list(tmp_path.iterdir())

        generate.preview_files(
            context={'cookiecutter': {'food': 'pizzä'}},
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        new_files = list(tmp_path.iterdir())
        assert new_files == original_files

    def test_preview_files_with_conditional_content(self, tmp_path) -> None:
        """Verify conditional templates are rendered correctly in preview."""
        preview = generate.preview_files(
            context={
                'cookiecutter': {
                    'food': 'pizzä',
                    '_jinja2_env_vars': {'lstrip_blocks': True, 'trim_blocks': True},
                }
            },
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        conditions_file = None
        for f in preview['files']:
            if 'simple-with-conditions' in f['source']:
                conditions_file = f
                break

        assert conditions_file is not None
        assert 'content' in conditions_file
        assert 'I eat pizzä' in conditions_file['content']


class TestPreviewFile:
    """Tests for preview_file function."""

    def test_preview_file_returns_correct_structure(self) -> None:
        """Verify preview_file returns expected dictionary structure."""
        from cookiecutter.environment import StrictEnvironment
        from cookiecutter.utils import work_in

        context = {'cookiecutter': {'food': 'pizza'}}
        env = StrictEnvironment(context=context)

        with work_in('tests/test-generate-files/input{{cookiecutter.food}}'):
            result = generate.preview_file(
                project_dir='/tmp/test',
                infile='simple.txt',
                context=context,
                env=env,
            )

        assert result is not None
        assert result['source'] == 'simple.txt'
        assert result['destination'] == '/tmp/test/simple.txt'
        assert result['is_binary'] is False
        assert result['is_copy_only'] is False
        assert 'content' in result


class TestRenderDirName:
    """Tests for render_dir_name function."""

    def test_render_dir_name_basic(self) -> None:
        """Verify render_dir_name renders template correctly."""
        from cookiecutter.environment import StrictEnvironment

        context = {'cookiecutter': {'food': 'pizza'}}
        env = StrictEnvironment(context=context)

        result = generate.render_dir_name(
            dirname='input{{cookiecutter.food}}',
            context=context,
            output_dir='/tmp/output',
            environment=env,
        )

        assert str(result) == '/tmp/output/inputpizza'

    def test_render_dir_name_raises_on_empty(self) -> None:
        """Verify render_dir_name raises EmptyDirNameException for empty dirname."""
        from cookiecutter.environment import StrictEnvironment
        from cookiecutter.exceptions import EmptyDirNameException

        context = {'cookiecutter': {}}
        env = StrictEnvironment(context=context)

        with pytest.raises(EmptyDirNameException):
            generate.render_dir_name(
                dirname='',
                context=context,
                output_dir='/tmp/output',
                environment=env,
            )


class TestMainPreview:
    """Tests for main.cookiecutter with preview=True."""

    def test_cookiecutter_with_preview_returns_dict(self, tmp_path, user_config_file) -> None:
        """Verify cookiecutter() with preview=True returns a dict instead of path."""
        result = main.cookiecutter(
            'tests/fake-repo-pre/',
            no_input=True,
            output_dir=str(tmp_path),
            config_file=user_config_file,
            preview=True,
        )

        assert isinstance(result, dict)
        assert 'context' in result
        assert 'project_dir' in result
        assert 'directories' in result
        assert 'files' in result

    def test_cookiecutter_preview_vs_normal_generation(
        self, tmp_path, user_config_file
    ) -> None:
        """Verify preview contains same info as actual generation."""
        preview = main.cookiecutter(
            'tests/fake-repo-pre/',
            no_input=True,
            output_dir=str(tmp_path),
            config_file=user_config_file,
            preview=True,
        )

        generated_path = main.cookiecutter(
            'tests/fake-repo-pre/',
            no_input=True,
            output_dir=str(tmp_path),
            config_file=user_config_file,
            overwrite_if_exists=True,
            preview=False,
        )

        assert preview['project_dir'] == generated_path

        generated_files = list(Path(generated_path).rglob('*'))
        generated_file_paths = [str(f) for f in generated_files if f.is_file()]

        preview_destinations = [f['destination'] for f in preview['files']]

        for dest in preview_destinations:
            assert dest in generated_file_paths or Path(dest).exists()

    def test_cookiecutter_preview_does_not_create_files(
        self, tmp_path, user_config_file
    ) -> None:
        """Verify preview mode does not create any files."""
        original_contents = list(tmp_path.iterdir())

        main.cookiecutter(
            'tests/fake-repo-pre/',
            no_input=True,
            output_dir=str(tmp_path),
            config_file=user_config_file,
            preview=True,
        )

        new_contents = list(tmp_path.iterdir())
        assert new_contents == original_contents


class TestCliPreview:
    """Tests for CLI --preview option."""

    @pytest.fixture
    def cli_runner(self):
        """Fixture for CLI runner."""
        runner = CliRunner()

        def cli_main_func(*cli_args, **cli_kwargs):
            return runner.invoke(cli_main, cli_args, **cli_kwargs)

        return cli_main_func

    def test_cli_preview_json_output(self, cli_runner, tmp_path) -> None:
        """Verify CLI --preview outputs valid JSON."""
        result = cli_runner(
            'tests/fake-repo-pre/',
            '--no-input',
            '--output-dir',
            str(tmp_path),
            '--default-config',
            '--preview',
        )

        assert result.exit_code == 0

        preview = json.loads(result.output)
        assert 'context' in preview
        assert 'project_dir' in preview
        assert 'directories' in preview
        assert 'files' in preview

    def test_cli_preview_text_output(self, cli_runner, tmp_path) -> None:
        """Verify CLI --preview --preview-format=text outputs readable text."""
        result = cli_runner(
            'tests/fake-repo-pre/',
            '--no-input',
            '--output-dir',
            str(tmp_path),
            '--default-config',
            '--preview',
            '--preview-format=text',
        )

        assert result.exit_code == 0
        assert 'COOKIECUTTER PREVIEW' in result.output
        assert 'PROJECT DIRECTORY' in result.output
        assert 'CONTEXT VARIABLES' in result.output
        assert 'DIRECTORY STRUCTURE' in result.output
        assert 'FILES' in result.output

    def test_cli_preview_does_not_create_files(self, cli_runner, tmp_path) -> None:
        """Verify CLI preview does not create files."""
        original_contents = list(tmp_path.iterdir())

        cli_runner(
            'tests/fake-repo-pre/',
            '--no-input',
            '--output-dir',
            str(tmp_path),
            '--default-config',
            '--preview',
        )

        new_contents = list(tmp_path.iterdir())
        assert new_contents == original_contents


class TestPreviewEdgeCases:
    """Tests for preview mode edge cases."""

    def test_preview_with_binary_files(self, tmp_path) -> None:
        """Verify binary files are handled correctly in preview."""
        preview = generate.preview_files(
            context={'cookiecutter': {'binary_test': 'binary_files'}},
            repo_dir='tests/test-generate-binaries',
            output_dir=tmp_path,
        )

        binary_files = [f for f in preview['files'] if f['is_binary']]
        text_files = [f for f in preview['files'] if not f['is_binary']]

        assert len(binary_files) > 0
        assert len(text_files) > 0

        for bf in binary_files:
            assert 'content' not in bf

        for tf in text_files:
            if not tf['is_copy_only']:
                assert 'content' in tf

    def test_preview_with_copy_without_render(self, tmp_path) -> None:
        """Verify _copy_without_render files are marked correctly."""
        preview = generate.preview_files(
            context={
                'cookiecutter': {
                    'repo_name': 'testrepo',
                    '_copy_without_render': ['*.yml', 'not_rendered/*'],
                }
            },
            repo_dir='tests/test-generate-copy-without-render',
            output_dir=tmp_path,
        )

        copy_only_files = [f for f in preview['files'] if f['is_copy_only']]
        rendered_files = [f for f in preview['files'] if not f['is_copy_only']]

        assert len(copy_only_files) > 0
        assert len(rendered_files) > 0

        for f in copy_only_files:
            assert '.yml' in f['source'] or 'not_rendered' in f['source']
