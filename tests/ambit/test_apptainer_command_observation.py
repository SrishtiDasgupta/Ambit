import base64

import pytest

from src.ambit.apptainer_command_observation import observe_apptainer_command


def decoded(value):
    return base64.b64decode(value['data'], validate=True)


@pytest.mark.parametrize('action,tail', [('exec', (b'/bin/true',)), ('run', (b'', b'arg with spaces')), ('shell', ())])
def test_supported_action_preserves_selector_and_workload_bytes_without_claiming_effect(action, tail):
    result = observe_apptainer_command((b'renamed-runtime', action.encode(), b'image\xff.sif', *tail))
    assert result['disposition'] == 'action-command-observed'
    assert result['action'] == action
    assert decoded(result['image_selector']) == b'image\xff.sif'
    assert tuple(decoded(value) for value in result['workload_arguments']) == tail
    assert result['image_sha256'] is None
    assert result['container_launch_outcome'] == 'unknown'
    assert result['container_membership_established'] is False


def test_options_are_parsed_only_before_the_container_selector():
    argv = (b'arbitrary-name', b'exec', b'--cleanenv', b'--bind=/a:/b', b'--pwd', b'/b',
            b'image.sif', b'/bin/program', b'--unknown-workload-option')
    result = observe_apptainer_command(argv)
    assert result['disposition'] == 'action-command-observed'
    assert decoded(result['image_selector']) == b'image.sif'
    assert decoded(result['workload_arguments'][-1]) == b'--unknown-workload-option'


@pytest.mark.parametrize('argv', [(), (b'apptainer',),
    (b'apptainer', b'exec'), (b'apptainer', b'exec', b'image.sif'),
    (b'apptainer', b'exec', b'--future-option', b'image.sif', b'true'),
    (b'apptainer', b'exec', b'--bind'),
    (b'apptainer', b'--debug', b'exec', b'image.sif', b'true'),
    (b'apptainer', b'instance', b'start', b'image.sif', b'name'),
    (b'apptainer', b'shell', b'image.sif', b'unexpected'),
    (b'apptainer', b'exec', b'--help', b'image.sif', b'true')])
def test_unadmitted_or_ambiguous_syntax_stays_unresolved(argv):
    result = observe_apptainer_command(argv)
    assert result['disposition'] == 'unresolved'
    assert result['image_selector'] is None
    assert result['container_launch_outcome'] == 'unknown'


def test_end_of_options_and_remote_selector_are_not_path_normalized():
    result = observe_apptainer_command((b'apptainer', b'run', b'--', b'../image.sif', b'--help'))
    assert decoded(result['image_selector']) == b'../image.sif'
    result = observe_apptainer_command((b'apptainer', b'exec', b'docker://example/image:tag', b'true'))
    assert decoded(result['image_selector']) == b'docker://example/image:tag'
    assert result['image_sha256'] is None


@pytest.mark.parametrize('argv', [None, ['apptainer'], (b'apptainer', b'bad\0arg'), ('apptainer',)])
def test_incomplete_or_non_byte_vectors_are_rejected(argv):
    with pytest.raises(ValueError):
        observe_apptainer_command(argv)
