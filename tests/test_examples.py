#!/usr/bin/env python3
"""
Test suite for all py2max examples.

This test file imports and runs all examples to ensure they work correctly
and don't break as the library evolves.
"""

import os
import sys
from pathlib import Path

import pytest

from py2max.core.common import Rect

# Add the tests/examples directory to the path so we can import examples
examples_dir = Path(__file__).parent / "examples"
sys.path.insert(0, str(examples_dir))


class TestQuickstartExamples:
    """Test quickstart examples."""

    def test_basic_patch(self):
        """Test basic patch creation example."""
        from quickstart.basic_patch import create_basic_patch

        patch = create_basic_patch()
        assert patch is not None
        assert len(patch._boxes) == 3  # osc, gain, dac
        assert len(patch._lines) == 3  # osc -> gain, gain -> left and right
        assert patch._path == "my-first-patch.maxpat"

    def test_layout_examples(self):
        """Test layout examples."""
        from quickstart.layout_examples import (
            grid_layout_example,
            flow_layout_example,
            object_help_example,
            connection_validation_example,
        )

        # Test grid layout
        grid_patch = grid_layout_example()
        assert len(grid_patch._boxes) == 7  # 5 oscillators, level, dac
        assert len(grid_patch._lines) == 7

        # Test flow layout
        flow_patch = flow_layout_example()
        assert len(flow_patch._boxes) == 5
        assert len(flow_patch._lines) == 5

        # Test object help
        help_patch, help_text, methods, attrs, inlets, outlets = object_help_example()
        assert help_patch is not None
        # help_text can be None if no help is available
        assert methods >= 0  # Allow 0 if no methods found
        assert attrs >= 0  # Allow 0 if no attributes found
        assert inlets > 0
        assert outlets > 0

        # Test connection validation
        val_patch, error_occurred = connection_validation_example()
        assert val_patch is not None
        assert error_occurred is True


class TestLayoutExampleScripts:
    """Run the shipped layout example scripts to guard against them breaking.

    The columnar example previously used ``layout="columnar"`` -- which raised
    NotImplementedError -- yet nothing imported it, so the breakage shipped (L1).
    These smoke tests ensure the scripts run end-to-end.
    """

    def test_columnar_layout_example_runs(self):
        from layout.columnar_layout_examples import (
            create_multi_voice_patch,
            create_typical_synth_patch,
        )

        # each builds and saves a patch; must not raise
        create_typical_synth_patch()
        create_multi_voice_patch()


class TestTutorialExamples:
    """Test tutorial examples."""

    def test_simple_synthesis(self):
        """Test simple synthesis tutorial."""
        from tutorial.simple_synthesis import create_chord_synthesizer

        patch = create_chord_synthesizer()
        assert patch is not None
        # 3 oscs + 3 gains + 3 gain_mults + mixer + master_vol + master_mult + output = 13
        assert len(patch._boxes) >= 13
        assert len(patch._lines) >= 9  # Multiple connections

    def test_signal_processing_chain(self):
        """Test signal processing chain tutorial."""
        from tutorial.signal_processing_chain import create_fx_chain

        patch = create_fx_chain()
        assert patch is not None
        assert len(patch._boxes) >= 15  # Many processing objects
        assert len(patch._lines) >= 12  # Many connections

    def test_interactive_controller(self):
        """Test interactive controller tutorial."""
        from tutorial.interactive_controller import create_midi_controller

        patch = create_midi_controller()
        assert patch is not None
        # MIDI in + 8 controllers (4 objects each) + preset system + comments
        assert len(patch._boxes) >= 35
        assert len(patch._lines) == 36

    def test_generative_music(self):
        """Test generative music tutorial."""
        from tutorial.generative_music import create_generative_music

        patch = create_generative_music()
        assert patch is not None
        # Complex system with many objects
        assert len(patch._boxes) >= 40
        assert len(patch._lines) >= 35
        boxes = patch._objects

        def feeds(box, inlet):
            return [
                boxes[ln.src]
                for ln in patch._lines
                if ln.dst == box.id and ln.destination[1] == inlet
            ]

        # Only [1( and [0( reach the metro's left inlet: a number there starts
        # or stops it, so a bang-driven "/" that outputs 0 silenced the patch
        metro = next(b for b in patch._boxes if b.text.startswith("metro"))
        assert sorted(b.text for b in feeds(metro, 0)) == ["0", "1"]
        assert [b.maxclass for b in feeds(metro, 1)] == ["flonum"]  # interval

        # adsr~ starts on a non-zero number; it has no bang method
        envs = [b for b in patch._boxes if b.text.startswith("adsr~")]
        assert len(envs) == 4
        for env in envs:
            assert [(b.maxclass, b.text) for b in feeds(env, 0)] == [("message", "1")]
            assert "@maxsustain" in env.text  # nothing sends the release 0
        assert all(isinstance(b.patching_rect, Rect) for b in patch._boxes)
        assert not [f for f in patch.lint() if f.severity == "error"]


class TestLayoutExamples:
    """Test layout examples."""

    def test_grid_layout_examples(self):
        """Test grid layout examples."""
        from layout.grid_layout_examples import (
            create_basic_grid_horizontal,
            create_basic_grid_vertical,
            create_clustered_grid,
            create_mixed_layout,
            create_large_clustered_patch,
        )

        # Test horizontal grid
        h_patch = create_basic_grid_horizontal()
        assert len(h_patch._boxes) == 15  # 12 oscillators, mixer, gain, dac

        # Test vertical grid
        v_patch = create_basic_grid_vertical()
        assert len(v_patch._boxes) == 15

        # Test clustered grid
        c_patch = create_clustered_grid()
        assert len(c_patch._boxes) >= 10
        assert len(c_patch._lines) >= 9

        # Test mixed layout
        m_patch = create_mixed_layout()
        assert len(m_patch._boxes) >= 13

        # Test large clustered patch
        l_patch = create_large_clustered_patch()
        assert len(l_patch._boxes) >= 35

    def test_flow_layout_examples(self):
        """Test flow layout examples."""
        from layout.flow_layout_examples import (
            create_horizontal_flow,
            create_vertical_flow,
            create_complex_flow,
            create_parallel_processing,
            create_feedback_flow,
        )

        # Test horizontal flow
        h_patch = create_horizontal_flow()
        assert len(h_patch._boxes) == 6
        assert len(h_patch._lines) == 6

        # Test vertical flow
        v_patch = create_vertical_flow()
        assert len(v_patch._boxes) >= 11
        assert len(v_patch._lines) >= 10

        # Test complex flow
        c_patch = create_complex_flow()
        assert len(c_patch._boxes) >= 9
        assert len(c_patch._lines) >= 8

        # Test parallel processing
        p_patch = create_parallel_processing()
        assert len(p_patch._boxes) >= 9
        assert len(p_patch._lines) >= 10

        # Test feedback flow
        f_patch = create_feedback_flow()
        assert len(f_patch._boxes) >= 8
        assert len(f_patch._lines) >= 8


def _assert_gated(patch, n_envelopes):
    """Each adsr~ takes exactly [1( and [0( in its left inlet."""
    envs = [b for b in patch._boxes if b.text and b.text.startswith("adsr~")]
    assert len(envs) == n_envelopes
    for env in envs:
        gates = sorted(
            patch._objects[ln.src].text
            for ln in patch._lines
            if ln.dst == env.id and ln.destination[1] == 0
        )
        assert gates == ["0", "1"]


class TestAdvancedExamples:
    """Test advanced examples."""

    def test_subpatchers(self):
        """Test subpatcher examples."""
        from advanced.subpatchers import (
            create_basic_subpatcher,
            create_nested_subpatchers,
        )

        # Test basic subpatcher
        basic_patch = create_basic_subpatcher()
        assert basic_patch is not None
        assert len(basic_patch._boxes) >= 3

        # Test nested subpatchers
        nested_patch = create_nested_subpatchers()
        assert nested_patch is not None
        assert len(nested_patch._boxes) >= 1

    def test_data_containers(self):
        """Test data container examples."""
        from advanced.data_containers import (
            create_wavetable_synth,
            create_sequencer,
            create_state_management,
        )

        # Test wavetable synth
        wave_patch = create_wavetable_synth()
        assert len(wave_patch._boxes) >= 7
        assert len(wave_patch._lines) >= 5

        # Test sequencer
        seq_patch = create_sequencer()
        assert len(seq_patch._boxes) >= 9
        assert len(seq_patch._lines) >= 6

        # Test state management
        state_patch = create_state_management()
        assert len(state_patch._boxes) >= 7
        assert len(state_patch._lines) >= 10

    def test_connection_patterns(self):
        """Test connection pattern examples."""
        from advanced.connection_patterns import (
            create_fan_out_example,
            create_feedback_delay,
            create_matrix_mixer,
            create_matrix_mixer_host,
        )

        # Test fan-out
        fanout_patch = create_fan_out_example()
        assert len(fanout_patch._boxes) >= 8
        assert len(fanout_patch._lines) >= 12

        # Test feedback delay
        feedback_patch = create_feedback_delay()
        assert len(feedback_patch._boxes) >= 6
        assert len(feedback_patch._lines) >= 6

        # Test matrix mixer abstraction: 4 signal inlets + 1 control inlet,
        # 4 outlets, each kind at distinct x (Max numbers ports by x)
        matrix_patch = create_matrix_mixer()
        assert len(matrix_patch._boxes) >= 24
        assert len(matrix_patch._lines) >= 32
        for kind, count in (("inlet", 5), ("outlet", 4)):
            xs = [b.patching_rect.x for b in matrix_patch._boxes if b.maxclass == kind]
            assert len(set(xs)) == count

        # The host instantiates the abstraction by file name
        host = create_matrix_mixer_host()
        mixer = next(b for b in host._boxes if b.text == "matrix-mixer")
        assert (mixer.numinlets, mixer.numoutlets) == (5, 4)
        assert sum(ln.dst == mixer.id for ln in host._lines) == 5

    def test_error_handling(self):
        """Test error handling examples."""
        from advanced.error_handling import (
            create_robust_patch,
            demonstrate_connection_validation,
        )

        # Test robust patch creation
        robust_patch = create_robust_patch("robust-test.maxpat")
        assert robust_patch is not None
        assert len(robust_patch._boxes) >= 3

        # Test validation demonstration
        val_patch = demonstrate_connection_validation()
        assert val_patch is not None
        assert len(val_patch._boxes) >= 2

    def test_performance_optimization(self):
        """Test performance optimization examples."""
        from advanced.performance_optimization import (
            create_large_patch_efficiently,
            process_many_patches,
            create_optimized_signal_chain,
        )

        # Test large patch
        large_patch = create_large_patch_efficiently()
        assert len(large_patch._boxes) == 202  # 100 voices x 2, mixer, dac~
        assert len(large_patch._lines) == 202
        assert not [f for f in large_patch.lint() if f.code != "W-OVERLAP"]

        # Test batch processing
        configs = [
            {"filename": f"test-{i}.maxpat", "objects": [{"text": f"cycle~ {440 + i}"}]}
            for i in range(3)
        ]
        results = process_many_patches(configs)
        assert len(results) == 3

        # Test optimized chain
        opt_patch = create_optimized_signal_chain()
        assert len(opt_patch._boxes) >= 8
        assert len(opt_patch._lines) >= 7

    def test_custom_extensions(self):
        """Test custom extension examples."""
        from advanced.custom_extensions import (
            create_custom_synthesizer,
            create_modular_system,
        )

        # Test custom synthesizer
        custom_patch = create_custom_synthesizer()
        assert custom_patch is not None
        assert len(custom_patch._boxes) >= 15
        _assert_gated(custom_patch, 1)

        # Test modular system
        modular_patch = create_modular_system()
        assert modular_patch is not None
        _assert_gated(modular_patch, 2)
        assert len(modular_patch._boxes) >= 25


class TestAPIExamples:
    """Test API examples."""

    def test_patcher_api_examples(self):
        """Test patcher API examples."""
        from api.patcher_api_examples import (
            demonstrate_patcher_creation,
            demonstrate_object_creation,
            demonstrate_connections,
            demonstrate_layout_management,
            demonstrate_file_operations,
            demonstrate_patch_introspection,
        )

        # Test patcher creation
        patchers = demonstrate_patcher_creation()
        assert len(patchers) == 6

        # Test object creation
        obj_patch = demonstrate_object_creation()
        assert len(obj_patch._boxes) >= 10

        # Test connections
        conn_patch = demonstrate_connections()
        assert len(conn_patch._lines) >= 6

        # Test layout management
        grid_patch, flow_patch = demonstrate_layout_management()
        assert len(grid_patch._boxes) >= 5
        assert len(flow_patch._boxes) >= 4

        # Test file operations
        orig_patch, mod_patch = demonstrate_file_operations()
        assert orig_patch is not None
        assert mod_patch is not None

        # Test introspection
        intro_patch = demonstrate_patch_introspection()
        assert len(intro_patch._boxes) >= 3

    def test_box_api_examples(self):
        """Test box API examples."""
        from api.box_api_examples import (
            demonstrate_object_help,
            demonstrate_inlet_outlet_introspection,
            demonstrate_object_properties,
            demonstrate_object_validation,
            demonstrate_object_types,
        )

        # Test object help
        help_patch = demonstrate_object_help()
        assert len(help_patch._boxes) >= 5

        # Test I/O introspection
        io_patch = demonstrate_inlet_outlet_introspection()
        assert len(io_patch._boxes) >= 7

        # Test object properties
        props_patch = demonstrate_object_properties()
        assert len(props_patch._boxes) >= 3

        # Test validation
        val_patch = demonstrate_object_validation()
        assert len(val_patch._boxes) >= 3

        # Test object types
        types_patch = demonstrate_object_types()
        assert len(types_patch._boxes) >= 15


class TestExampleExecution:
    """Test that examples can be executed as scripts."""

    def test_example_scripts_run(self):
        """Test that example scripts can be executed without errors."""
        import subprocess

        example_files = [
            "quickstart/basic_patch.py",
            "tutorial/simple_synthesis.py",
            "layout/grid_layout_examples.py",
            "advanced/subpatchers.py",
        ]

        for example_file in example_files:
            example_path = examples_dir / example_file
            if example_path.exists():
                # Run the example script
                result = subprocess.run(
                    [sys.executable, str(example_path)],
                    capture_output=True,
                    text=True,
                    cwd=os.getcwd(),
                )

                # Check that it ran without errors
                assert result.returncode == 0, (
                    f"Example {example_file} failed with: {result.stderr}"
                )
                assert len(result.stdout) > 0, (
                    f"Example {example_file} produced no output"
                )


class TestExamplePatchesLintClean:
    """Every shipped example patch must be Max-valid: zero lint errors.

    This is the corpus scanner the validation plan called for -- it re-lints the
    real generated patches, which is exactly what would have caught the invalid
    control->signal connections that once shipped in these examples.
    """

    def test_layout_example_patches_have_no_lint_errors(self, tmp_path, monkeypatch):
        import glob

        # a private directory: in flat output mode the shared one also holds
        # other tests' patches, some invalid on purpose
        monkeypatch.chdir(tmp_path)

        from layout.columnar_layout_examples import (
            create_multi_voice_patch,
            create_typical_synth_patch,
        )
        from layout.flow_layout_examples import (
            create_complex_flow,
            create_feedback_flow,
            create_horizontal_flow,
            create_parallel_processing,
            create_vertical_flow,
        )
        from layout.matrix_layout_examples import (
            create_effects_chain_matrix,
            create_parallel_voices_matrix,
            demonstrate_signal_chain_analysis,
        )
        from py2max import Patcher

        builders = [
            create_typical_synth_patch,
            create_multi_voice_patch,
            create_parallel_voices_matrix,
            create_effects_chain_matrix,
            demonstrate_signal_chain_analysis,
            create_horizontal_flow,
            create_vertical_flow,
            create_complex_flow,
            create_parallel_processing,
            create_feedback_flow,
        ]
        for build in builders:
            build()

        problems = []
        for path in sorted(glob.glob("*.maxpat")):
            errors = [
                f for f in Patcher.from_file(path).lint() if f.severity == "error"
            ]
            problems += [f"{path}: {f}" for f in errors]

        assert not problems, "example patches have lint errors:\n" + "\n".join(problems)


def test_examples_pass_validate():
    """Every example plays as written: no lint findings, mono dacs, silent VCAs."""
    from py2max.check import validate

    reports = validate([Path(__file__).parent / "examples"])
    assert [str(r) for r in reports] == []


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
