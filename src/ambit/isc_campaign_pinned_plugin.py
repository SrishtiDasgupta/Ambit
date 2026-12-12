"""Restrict pinned Hermes discovery to the installed receipt plugin for this process."""
from pathlib import Path
import stat

PLUGIN = Path('/opt/ambit/hermes-plugins/ambit-campaign-receipt')


def install_discovery() -> None:
    from hermes_cli.plugins import PluginManager
    expected = {'__init__.py', 'plugin.yaml'}
    if {p.name for p in PLUGIN.iterdir()} != expected:
        raise ValueError('Unexpected receipt plugin contents')
    for path in (*PLUGIN.parents, PLUGIN, *(PLUGIN / name for name in expected)):
        info = path.lstat()
        if info.st_uid or info.st_mode & 0o022 or stat.S_ISLNK(info.st_mode):
            raise PermissionError(path)

    def pinned(manager):
        manifests = manager._scan_directory(PLUGIN.parent, 'bundled')
        if len(manifests) != 1 or Path(manifests[0].path) != PLUGIN:
            raise ValueError('Unexpected Hermes plugin manifest')
        return manifests

    PluginManager._collect_directory_manifests = pinned
    PluginManager._scan_entry_points = lambda self: []


def verify_hooks() -> None:
    from hermes_cli.plugins import get_plugin_manager
    manager = get_plugin_manager()
    manager.discover_and_load()
    for hook in ('pre_api_request', 'post_api_request', 'post_tool_call', 'api_request_error'):
        callbacks = manager.iter_hook_callbacks(hook)
        if not any(Path(cb.__code__.co_filename) == PLUGIN / '__init__.py' for cb in callbacks):
            raise RuntimeError(f'Pinned receipt hook unavailable: {hook}')
