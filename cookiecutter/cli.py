"""Main `cookiecutter` CLI."""

from __future__ import annotations

import json
import os
import sys
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable
    from typing import Literal

    from click import Context, Parameter


import click

from cookiecutter import __version__
from cookiecutter.config import get_user_config
from cookiecutter.exceptions import (
    ContextDecodingException,
    EmptyDirNameException,
    FailedHookException,
    InvalidModeException,
    InvalidZipRepository,
    OutputDirExistsException,
    RepositoryCloneFailed,
    RepositoryNotFound,
    UndefinedVariableInTemplate,
    UnknownExtension,
)
from cookiecutter.log import configure_logger
from cookiecutter.main import cookiecutter


def version_msg() -> str:
    """Return the Cookiecutter version, location and Python powering it."""
    python_version = sys.version
    location = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f"Cookiecutter {__version__} from {location} (Python {python_version})"


def validate_extra_context(
    _ctx: Context, _param: Parameter, value: Iterable[str]
) -> OrderedDict[str, str] | None:
    """Validate extra context."""
    for string in value:
        if '=' not in string:
            msg = (
                f"EXTRA_CONTEXT should contain items of the form key=value; "
                f"'{string}' doesn't match that form"
            )
            raise click.BadParameter(msg)

    # Convert tuple -- e.g.: ('program_name=foobar', 'startsecs=66')
    # to dict -- e.g.: {'program_name': 'foobar', 'startsecs': '66'}
    return OrderedDict(s.split('=', 1) for s in value) or None


def list_installed_templates(
    default_config: bool | dict[str, Any], passed_config_file: str | None
) -> None:
    """List installed (locally cloned) templates. Use cookiecutter --list-installed."""
    config = get_user_config(passed_config_file, default_config)
    cookiecutter_folder: str = config['cookiecutters_dir']
    if not os.path.exists(cookiecutter_folder):
        click.echo(
            f"Error: Cannot list installed templates. "
            f"Folder does not exist: {cookiecutter_folder}"
        )
        sys.exit(-1)

    template_names = [
        folder
        for folder in os.listdir(cookiecutter_folder)
        if os.path.exists(
            os.path.join(cookiecutter_folder, folder, 'cookiecutter.json')
        )
    ]
    click.echo(f'{len(template_names)} installed templates: ')
    for name in template_names:
        click.echo(f' * {name}')


def _format_preview_text(preview: dict[str, Any]) -> None:
    """Format preview output as human-readable text."""
    import os

    click.echo('=' * 70)
    click.echo('COOKIECUTTER PREVIEW')
    click.echo('=' * 70)
    click.echo('')

    project_dir = preview.get('project_dir', 'N/A')
    click.echo('[Project Directory]')
    click.echo(f'  {project_dir}')
    click.echo('')

    context = preview.get('context', {})
    cookiecutter_ctx = context.get('cookiecutter', {})
    public_vars = {k: v for k, v in cookiecutter_ctx.items() if not k.startswith('_')}
    
    if public_vars:
        click.echo('[Context Variables]')
        max_key_len = max(len(k) for k in public_vars.keys()) if public_vars else 0
        for key, value in public_vars.items():
            padding = ' ' * (max_key_len - len(key))
            click.echo(f'  {key}{padding} = {value!r}')
        click.echo('')

    directories = preview.get('directories', [])
    files = preview.get('files', [])

    if directories or files:
        click.echo('[Directory Structure]')
        
        dirs_rel = []
        for d in directories:
            if d == project_dir:
                dirs_rel.append('.')
            else:
                rel = os.path.relpath(d, project_dir)
                dirs_rel.append(rel if rel != '.' else '.')
        dirs_rel = sorted(dirs_rel)

        file_info = []
        for f in files:
            dst = f.get('destination', '')
            try:
                rel = os.path.relpath(dst, project_dir)
            except ValueError:
                rel = dst
            file_info.append({
                'rel_path': rel,
                'is_binary': f.get('is_binary', False),
                'is_copy_only': f.get('is_copy_only', False),
                'content': f.get('content'),
            })
        file_info = sorted(file_info, key=lambda x: x['rel_path'])

        all_items = []
        for d in dirs_rel:
            all_items.append(('dir', d))
        for f in file_info:
            all_items.append(('file', f))
        
        all_items = sorted(all_items, key=lambda x: x[1] if x[0] == 'dir' else x[1]['rel_path'])

        for item_type, item in all_items:
            if item_type == 'dir':
                rel_path = item
                parts = rel_path.split(os.sep)
                indent = '  ' * (len(parts) - 1) if rel_path != '.' else ''
                name = parts[-1] if rel_path != '.' else project_dir
                click.echo(f'{indent}{name}/')
            else:
                f = item
                rel_path = f['rel_path']
                parts = rel_path.split(os.sep)
                indent = '  ' * (len(parts) - 1)
                name = parts[-1]
                
                flags = []
                if f['is_binary']:
                    flags.append('binary')
                if f['is_copy_only']:
                    flags.append('copy-only')
                flag_str = f' ({", ".join(flags)})' if flags else ''
                
                click.echo(f'{indent}{name}{flag_str}')

        click.echo('')

        files_with_content = [f for f in file_info if not f['is_binary'] and f['content']]
        if files_with_content:
            click.echo('[File Contents]')
            click.echo('-' * 70)
            
            for f in files_with_content:
                click.echo('')
                click.echo(f'File: {f["rel_path"]}')
                click.echo('-' * 40)
                
                content = f['content']
                lines = content.split('\n')
                
                if len(lines) <= 50:
                    for line in lines:
                        click.echo(f'  {line}')
                else:
                    for line in lines[:20]:
                        click.echo(f'  {line}')
                    click.echo('')
                    click.echo(f'  ... ({len(lines) - 40} more lines)')
                    click.echo('')
                    for line in lines[-20:]:
                        click.echo(f'  {line}')
            
            click.echo('')
            click.echo('-' * 70)

    click.echo('')
    click.echo('=' * 70)
    click.echo(f'Preview complete: {len(directories)} directories, {len(files)} files')
    click.echo('=' * 70)


@click.command(context_settings={"help_option_names": ['-h', '--help']})
@click.version_option(__version__, '-V', '--version', message=version_msg())
@click.argument('template', required=False)
@click.argument('extra_context', nargs=-1, callback=validate_extra_context)
@click.option(
    '--no-input',
    is_flag=True,
    help='Do not prompt for parameters and only use cookiecutter.json file content. '
    'Defaults to deleting any cached resources and redownloading them. '
    'Cannot be combined with the --replay flag.',
)
@click.option(
    '-c',
    '--checkout',
    help='branch, tag or commit to checkout after git clone',
)
@click.option(
    '--directory',
    help='Directory within repo that holds cookiecutter.json file '
    'for advanced repositories with multi templates in it',
)
@click.option(
    '-v', '--verbose', is_flag=True, help='Print debug information', default=False
)
@click.option(
    '--replay',
    is_flag=True,
    help='Do not prompt for parameters and only use information entered previously. '
    'Cannot be combined with the --no-input flag or with extra configuration passed.',
)
@click.option(
    '--replay-file',
    type=click.Path(),
    default=None,
    help='Use this file for replay instead of the default.',
)
@click.option(
    '-f',
    '--overwrite-if-exists',
    is_flag=True,
    help='Overwrite the contents of the output directory if it already exists',
)
@click.option(
    '-s',
    '--skip-if-file-exists',
    is_flag=True,
    help='Skip the files in the corresponding directories if they already exist',
    default=False,
)
@click.option(
    '-o',
    '--output-dir',
    default='.',
    type=click.Path(),
    help='Where to output the generated project dir into',
)
@click.option(
    '--config-file', type=click.Path(), default=None, help='User configuration file'
)
@click.option(
    '--default-config',
    is_flag=True,
    help='Do not load a config file. Use the defaults instead',
)
@click.option(
    '--debug-file',
    type=click.Path(),
    default=None,
    help='File to be used as a stream for DEBUG logging',
)
@click.option(
    '--accept-hooks',
    type=click.Choice(['yes', 'ask', 'no']),
    default='yes',
    help='Accept pre/post hooks',
)
@click.option(
    '-l', '--list-installed', is_flag=True, help='List currently installed templates.'
)
@click.option(
    '--keep-project-on-failure',
    is_flag=True,
    help='Do not delete project folder on failure',
)
@click.option(
    '--preview',
    is_flag=True,
    help='Preview the project generation without creating files. '
    'Outputs JSON with directory structure, file paths, and rendered content.',
)
@click.option(
    '--preview-format',
    type=click.Choice(['json', 'text']),
    default='json',
    help='Output format for preview mode (default: json)',
)
def main(
    template: str,
    extra_context: dict[str, Any],
    no_input: bool,
    checkout: str,
    verbose: bool,
    replay: bool | str,
    overwrite_if_exists: bool,
    output_dir: str,
    config_file: str | None,
    default_config: bool,
    debug_file: str | None,
    directory: str,
    skip_if_file_exists: bool,
    accept_hooks: Literal['yes', 'ask', 'no'],
    replay_file: str | None,
    list_installed: bool,
    keep_project_on_failure: bool,
    preview: bool,
    preview_format: Literal['json', 'text'],
) -> None:
    """Create a project from a Cookiecutter project template (TEMPLATE).

    Cookiecutter is free and open source software, developed and managed by
    volunteers. If you would like to help out or fund the project, please get
    in touch at https://github.com/cookiecutter/cookiecutter.
    """
    # Commands that should work without arguments
    if list_installed:
        list_installed_templates(default_config, config_file)
        sys.exit(0)

    # Raising usage, after all commands that should work without args.
    if not template or template.lower() == 'help':
        click.echo(click.get_current_context().get_help())
        sys.exit(0)

    configure_logger(stream_level='DEBUG' if verbose else 'INFO', debug_file=debug_file)

    # If needed, prompt the user to ask whether or not they want to execute
    # the pre/post hooks.
    if accept_hooks == "ask":
        _accept_hooks = click.confirm("Do you want to execute hooks?")
    else:
        _accept_hooks = accept_hooks == "yes"

    if replay_file:
        replay = replay_file

    try:
        result = cookiecutter(
            template,
            checkout,
            no_input,
            extra_context=extra_context,
            replay=replay,
            overwrite_if_exists=overwrite_if_exists,
            output_dir=output_dir,
            config_file=config_file,
            default_config=default_config,
            password=os.environ.get('COOKIECUTTER_REPO_PASSWORD'),
            directory=directory,
            skip_if_file_exists=skip_if_file_exists,
            accept_hooks=_accept_hooks,
            keep_project_on_failure=keep_project_on_failure,
            preview=preview,
        )
        if preview:
            if preview_format == 'json':
                click.echo(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
            else:
                _format_preview_text(result)
    except (
        ContextDecodingException,
        OutputDirExistsException,
        EmptyDirNameException,
        InvalidModeException,
        FailedHookException,
        UnknownExtension,
        InvalidZipRepository,
        RepositoryNotFound,
        RepositoryCloneFailed,
    ) as e:
        click.echo(e)
        sys.exit(1)
    except UndefinedVariableInTemplate as undefined_err:
        click.echo(f'{undefined_err.message}')
        click.echo(f'Error message: {undefined_err.error.message}')

        context_str = json.dumps(undefined_err.context, indent=4, sort_keys=True)
        click.echo(f'Context: {context_str}')
        sys.exit(1)


if __name__ == "__main__":
    main()
