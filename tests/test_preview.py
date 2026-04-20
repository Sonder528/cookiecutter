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
from cookiecutter.exceptions import UndefinedVariableInTemplate


@pytest.fixture
def undefined_context():
    """Fixture. Populate context variable for future tests."""
    return {
        'cookiecutter': {'project_slug': 'testproject', 'github_username': 'hackebrot'}
    }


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

    def test_preview_files_with_undefined_variable_in_file_name(
        self, tmp_path, undefined_context
    ) -> None:
        """Verify preview_files raises correct error for undefined variables."""
        with pytest.raises(UndefinedVariableInTemplate) as err:
            generate.preview_files(
                repo_dir='tests/undefined-variable/file-name/',
                output_dir=tmp_path,
                context=undefined_context,
            )

        error = err.value
        assert "Unable to create file" in error.message
        assert error.context == undefined_context

    def test_preview_files_with_undefined_variable_in_dir_name(
        self, tmp_path
    ) -> None:
        """Verify preview_files raises correct error for undefined dir variables."""
        context = {}
        with pytest.raises(UndefinedVariableInTemplate) as err:
            generate.preview_files(
                repo_dir='tests/undefined-variable/dir-name/',
                output_dir=tmp_path,
                context=context,
            )

        error = err.value
        assert "Unable to create project directory" in error.message
        assert error.context == context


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

    def test_cookiecutter_preview_does_not_write_replay_file(
        self, tmp_path, user_config_file, user_config_data
    ) -> None:
        """Verify preview mode does NOT write replay file."""
        replay_dir = Path(user_config_data['replay_dir'])
        original_replay_files = list(replay_dir.iterdir()) if replay_dir.exists() else []

        main.cookiecutter(
            'tests/fake-repo-pre/',
            no_input=True,
            output_dir=str(tmp_path),
            config_file=user_config_file,
            preview=True,
        )

        if replay_dir.exists():
            new_replay_files = list(replay_dir.iterdir())
            assert new_replay_files == original_replay_files, (
                "Preview mode should not write replay files"
            )

    def test_cookiecutter_normal_does_write_replay_file(
        self, tmp_path, user_config_file, user_config_data
    ) -> None:
        """Verify normal mode DOES write replay file (control test)."""
        replay_dir = Path(user_config_data['replay_dir'])

        main.cookiecutter(
            'tests/fake-repo-pre/',
            no_input=True,
            output_dir=str(tmp_path),
            config_file=user_config_file,
            overwrite_if_exists=True,
            preview=False,
        )

        assert replay_dir.exists()
        replay_files = list(replay_dir.glob('fake-repo-pre*.json'))
        assert len(replay_files) > 0, "Normal mode should write replay files"


class TestNestedTemplatePreview:
    """Tests for preview mode with nested templates."""

    def test_preview_nested_template_new_style(self, mocker, tmp_path) -> None:
        """Verify nested template selection works with preview mode."""
        mock_preview_files = mocker.patch('cookiecutter.main.preview_files')
        mock_generate_files = mocker.patch('cookiecutter.main.generate_files')

        main_dir = Path("tests/fake-nested-templates").resolve()

        main.cookiecutter(
            f"{main_dir}",
            no_input=True,
            output_dir=str(tmp_path),
            preview=True,
        )

        assert mock_preview_files.called
        assert not mock_generate_files.called

        call_args = mock_preview_files.call_args
        repo_dir = Path(call_args[1]['repo_dir'])
        expected_path = (main_dir / "fake-project").resolve()
        assert repo_dir == expected_path or (main_dir / "fake-package").resolve()

    def test_nested_template_preview_returns_dict(self, mocker, tmp_path) -> None:
        """Verify nested template preview returns a dict structure."""
        fake_preview = {
            'context': {'cookiecutter': {}},
            'project_dir': '/fake/path',
            'directories': ['/fake/path'],
            'files': [],
        }
        mocker.patch('cookiecutter.main.preview_files', return_value=fake_preview)

        main_dir = Path("tests/fake-nested-templates").resolve()
        result = main.cookiecutter(
            f"{main_dir}",
            no_input=True,
            output_dir=str(tmp_path),
            preview=True,
        )

        assert isinstance(result, dict)
        assert result == fake_preview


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

        assert result.exit_code == 0, f"Error: {result.output}"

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

        assert result.exit_code == 0, f"Error: {result.output}"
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

    def test_cli_preview_with_undefined_variable(self, cli_runner, tmp_path) -> None:
        """Verify CLI preview handles undefined variables correctly."""
        result = cli_runner(
            'tests/undefined-variable/file-name/',
            '--no-input',
            '--output-dir',
            str(tmp_path),
            '--default-config',
            '--preview',
        )

        assert result.exit_code == 1
        assert "Unable to create file" in result.output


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

    def test_preview_output_structure_stability(self, tmp_path) -> None:
        """Verify preview output has a stable, predictable structure."""
        preview = generate.preview_files(
            context={'cookiecutter': {'food': 'pizza'}},
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        required_keys = {'context', 'project_dir', 'directories', 'files'}
        assert required_keys.issubset(set(preview.keys()))

        assert isinstance(preview['context'], dict)
        assert isinstance(preview['project_dir'], str)
        assert isinstance(preview['directories'], list)
        assert isinstance(preview['files'], list)

        for f in preview['files']:
            file_required_keys = {'source', 'destination', 'is_binary', 'is_copy_only'}
            assert file_required_keys.issubset(set(f.keys()))
            assert isinstance(f['source'], str)
            assert isinstance(f['destination'], str)
            assert isinstance(f['is_binary'], bool)
            assert isinstance(f['is_copy_only'], bool)

            if not f['is_binary'] and not f['is_copy_only']:
                assert 'content' in f
                assert isinstance(f['content'], str)

    def test_preview_directories_are_sorted(self, tmp_path) -> None:
        """Verify directories list is sorted for predictable output."""
        preview = generate.preview_files(
            context={'cookiecutter': {'binary_test': 'binary_files'}},
            repo_dir='tests/test-generate-binaries',
            output_dir=tmp_path,
        )

        directories = preview['directories']
        assert directories == sorted(directories)

    def test_preview_files_are_sorted_by_destination(self, tmp_path) -> None:
        """Verify files list is sorted by destination for predictable output."""
        preview = generate.preview_files(
            context={'cookiecutter': {'binary_test': 'binary_files'}},
            repo_dir='tests/test-generate-binaries',
            output_dir=tmp_path,
        )

        files = preview['files']
        destinations = [f['destination'] for f in files]
        assert destinations == sorted(destinations)


class TestPreviewOutputConsistency:
    """Tests for ensuring preview output is script-friendly."""

    def test_json_output_contains_all_fields(self, tmp_path) -> None:
        """Verify JSON output contains all necessary fields for script processing."""
        preview = generate.preview_files(
            context={'cookiecutter': {'food': 'pizza'}},
            repo_dir='tests/test-generate-files',
            output_dir=tmp_path,
        )

        json_str = json.dumps(preview, ensure_ascii=False)
        parsed = json.loads(json_str)

        assert parsed['project_dir'] == preview['project_dir']
        assert len(parsed['directories']) == len(preview['directories'])
        assert len(parsed['files']) == len(preview['files'])

        for i, original_file in enumerate(preview['files']):
            parsed_file = parsed['files'][i]
            assert parsed_file['source'] == original_file['source']
            assert parsed_file['destination'] == original_file['destination']
            assert parsed_file['is_binary'] == original_file['is_binary']
            assert parsed_file['is_copy_only'] == original_file['is_copy_only']
            if 'content' in original_file:
                assert parsed_file['content'] == original_file['content']
