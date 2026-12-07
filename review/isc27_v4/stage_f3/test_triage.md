# Full-suite failure triage

The same 35 IDs were rerun after the Stage F2 package was complete. Outside the sandbox 28 passed. The seven registry cases passed with the observation time fixed at 4 October 2026 via the existing testable clock argument. The registry code and tests were left intact. No instrument defect was reproduced in these cases.

| Test | Classification | Evidence |
| --- | --- | --- |
| `test_delivery_batch_c.py::test_rate_driver_counts_completed_pairs_in_each_interval` | environment-dependent | The paced TCP driver passed with loopback access. |
| `test_isc_perf_workload.py::test_native_benchmark_executes_and_counts_each_operation` | environment-dependent | The TCP benchmark passed with loopback access. |
| `test_network_disconnect_diagnostic.py::test_deployment_ansible_environment_renders_a_compilable_header` | environment-dependent | The real Ansible render and compiler check passed outside the sandbox. |
| `test_network_disconnect_qualification.py::test_actual_ansible_configuration_render_is_canonical_not_literal_backslash_n` | environment-dependent | The installed Ansible renderer passed outside the sandbox. |
| `test_network_remaining_diagnostic.py::test_actual_fixture_preserves_failed_send_and_blocked_read_continuation[blocked-pipe-read]` | environment-dependent | The fixture passed with real local pipe and socket operations available. |
| `test_network_remaining_diagnostic.py::test_actual_fixture_preserves_failed_send_and_blocked_read_continuation[blocked-socket-read]` | environment-dependent | The fixture passed with real local socket operations available. |
| `test_network_remaining_diagnostic.py::test_actual_fixture_preserves_failed_send_and_blocked_read_continuation[unconnected-send]` | environment-dependent | The fixture passed with real socket operations available. |
| `test_network_socket_accept_optional_address.py::test_accept_without_address_is_retained_and_requires_actual_accepted_socket` | environment-dependent | The socket bind assertion passed outside the sandbox. |
| `test_network_socket_relative_path.py::test_real_relative_unix_connection_is_accepted_by_native_validator[transfer]` | environment-dependent | The real UNIX bind/connect and transfer validator passed outside the sandbox. |
| `test_network_socket_relative_path.py::test_real_relative_unix_connection_is_accepted_by_native_validator[shutdown]` | environment-dependent | The real UNIX bind/connect and shutdown validator passed outside the sandbox. |
| `test_network_socket_subtree_qualification.py::test_descriptor_workload_performs_real_io_without_native_capture_claim` | environment-dependent | The descriptor workload passed with its UNIX socket available. |
| `test_observation_first_capture.py::test_live_transport_does_not_wait_for_receiver_acknowledgement` | environment-dependent | The local transport bind and handshake passed outside the sandbox. |
| `test_phase0_repository_coherence.py::test_active_ambit_markdown_links_resolve` | environment-dependent | The links resolved in the completed Stage F2 tree. |
| `test_production_native_run_registry.py::test_refuses_changed_plan_or_unknown_attempt` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_native_run_registry.py::test_binds_selector_once_to_scheduler_identity_and_exact_shape` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_native_run_registry.py::test_v02_binding_preserves_exact_scheduler_node_address_map` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_native_run_registry.py::test_v03_binding_preserves_scheduler_selectors_and_resolver_identity` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_native_run_registry.py::test_binds_only_consecutive_preregistered_steps_in_one_job` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_native_run_registry.py::test_refuses_a_nonconsecutive_first_workload_step` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_native_run_registry.py::test_refuses_shape_uid_and_job_identity_reuse` | obsolete | The static October selector had expired in December. Injecting an in-window observation clock made the test pass. |
| `test_production_network_qualification_service.py::test_service_owns_one_exact_dns_exchange_and_tcp_accept` | environment-dependent | The loopback service starts outside the sandbox and the expected outcome passed. |
| `test_production_network_qualification_service.py::test_service_rejects_an_unexpected_dns_query` | environment-dependent | The loopback service starts outside the sandbox and the expected outcome passed. |
| `test_production_network_qualification_service.py::test_service_rejects_tcp_payload_bytes` | environment-dependent | The loopback service starts outside the sandbox and the expected outcome passed. |
| `test_production_network_qualification_service.py::test_service_timeout_fails_closed_and_abort_is_idempotent` | environment-dependent | The loopback service starts outside the sandbox and the expected outcome passed. |
| `test_slurm_observer_dns_controls.py::test_real_dns_control_exchanges_packets_without_any_observer` | environment-dependent | The independent DNS exchange passed with loopback access. |
| `test_slurm_observer_hook.py::test_saturated_observer_does_not_deny_any_callback` | environment-dependent | The saturated local receiver test passed outside the sandbox. |
| `test_slurm_observer_network_controls.py::test_staged_worker_is_readable_under_the_actual_private_driver_umask` | environment-dependent | The private-umask fixture passed with its subprocess and sockets available. |
| `test_slurm_observer_network_controls.py::test_real_independent_background_traffic_keeps_its_first_resource_ports_reserved` | environment-dependent | The background traffic and port allocation passed with loopback access. |
| `test_slurm_observer_network_controls.py::test_complete_real_worker_output_reaches_rank_validation` | environment-dependent | The real worker and rank-validation fixture passed with loopback access. |
| `test_slurm_observer_network_controls.py::test_real_worker_exercises_tcp_udp_and_finishes_without_observer` | environment-dependent | The TCP and UDP worker passed with loopback access. |
| `test_slurm_observer_network_controls.py::test_calibration_connect_is_blocking_at_the_actual_socket_call` | environment-dependent | The timed TCP connection passed with loopback access. |
| `test_slurm_observer_network_failure.py::test_real_fault_work_generates_activity_and_child_execs_without_any_observer` | environment-dependent | The real fault workload passed with loopback access. |
| `test_slurm_observer_notice.py::test_one_exact_notice_is_queued_without_waiting_for_reader` | environment-dependent | The local notice receiver test passed outside the sandbox. |
| `test_slurm_observer_notice.py::test_full_receiver_queue_does_not_hold_or_fail_work` | environment-dependent | The full local receiver queue test passed outside the sandbox. |
| `test_slurm_observer_notice.py::test_oversized_notice_is_not_truncated_or_sent` | environment-dependent | The socket-based oversized notice check passed outside the sandbox. |
