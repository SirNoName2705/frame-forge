from unittest.mock import Mock

import numpy as np

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.live_microphone import LiveMicrophone
from frame_forge.pipeline.controller import PipelineController


def test_virtual_camera_delays_only_current_live_frames(tmp_path):
    config = RuntimeConfig(paths=resolve_paths(local_dir_override=tmp_path), width=32, height=32)
    controller = PipelineController(config)
    sink = controller.vcam_sink = Mock(is_open=True)

    def publish(value: int):
        frame = np.full((32, 32, 3), value, dtype=np.uint8)
        controller.frame_buffer.update(frame, frame, generation=controller._output_pacer.generation)
        return frame

    try:
        controller.set_vcam_delay(20)
        first = publish(1)
        assert not controller._write_virtual_frame(0.0, 100)
        first[:] = 99
        publish(2)
        assert not controller._write_virtual_frame(0.01, 100)
        publish(3)
        assert controller._write_virtual_frame(0.02, 100)
        assert np.all(sink.write_frame.call_args.args[0] == 1)

        controller.set_source("sample_loop")
        sample = publish(4)
        assert controller._write_virtual_frame(0.03, 100)
        assert sink.write_frame.call_args.args[0] is sample
        controller.set_source("camera")
        assert not controller._write_virtual_frame(0.04, 100)
        latest = publish(5)
        assert not controller._write_virtual_frame(0.05, 100)
        controller.set_vcam_delay(0)
        assert controller._write_virtual_frame(0.06, 100)
        assert sink.write_frame.call_args.args[0] is latest
    finally:
        controller.shutdown()


def test_virtual_microphone_delay_discards_pending_pcm_on_route_change_and_reset():
    output = Mock()
    microphone = LiveMicrophone(output)
    microphone.set_send_delay(20)
    microphone._submit_live(b"first")
    microphone._submit_live(b"second")
    output.submit.assert_not_called()
    microphone._submit_live(b"third")
    output.submit.assert_called_once_with(b"first")
    output.submit.reset_mock()

    microphone.set_source("new route")
    microphone._submit_live(b"new first")
    microphone._submit_live(b"new second")
    output.submit.assert_not_called()
    microphone._submit_live(b"new third")
    output.submit.assert_called_once_with(b"new first")

    microphone.set_send_delay(0)
    microphone._submit_live(b"now")
    assert output.submit.call_args.args == (b"now",)
