#!/usr/bin/env python3
"""
Advanced Usage: Performance Optimization
=========================================

Examples demonstrating optimization for large patches and memory management.

This example is used in:
- docs/source/user_guide/advanced_usage.rst
"""

from py2max import Patcher


def create_large_patch_efficiently():
    """Create large patches with performance optimizations."""
    # Disable clustering for large patches if speed is critical
    p = Patcher(
        "large-patch.maxpat",
        layout="grid",
        cluster_connected=False,  # Faster for 100+ objects
        validate_connections=False,
    )  # Skip validation for speed

    # Batch object creation: 100 quiet voices, 200 objects in all
    voices = []
    for i in range(100):
        osc = p.add_textbox(f"cycle~ {220 + i}")
        level = p.add_textbox("*~ 0.005")
        voices.append((osc, level))

    # Batch connection creation: each voice into one mixer, then stereo out
    mix = p.add_textbox("+~")
    dac = p.add_textbox("dac~")
    for osc, level in voices:
        p.add_line(osc, level)
        p.add_line(level, mix)
    p.add_line(mix, dac)
    p.add_line(mix, dac, inlet=1)

    # Single layout optimization at the end
    p.optimize_layout()
    p.save()

    return p


def process_many_patches(patch_configs):
    """Process multiple patches with memory management."""
    results = []

    for config in patch_configs:
        # Create patch
        p = Patcher(config["filename"])

        # Add objects and cords based on config
        boxes = [p.add_textbox(obj["text"]) for obj in config["objects"]]
        for src, dst, outlet, inlet in config.get("lines", []):
            p.add_line(boxes[src], boxes[dst], outlet=outlet, inlet=inlet)

        # Process and save
        p.optimize_layout()
        p.save()

        # Store results before cleanup
        results.append({"filename": config["filename"], "object_count": len(p._boxes)})

        # Explicit cleanup for large numbers of patches
        del p

    return results


def create_optimized_signal_chain():
    """Create an optimized signal processing chain."""
    # Use flow layout for optimal signal routing
    p = Patcher("optimized-chain.maxpat", layout="flow", flow_direction="horizontal")

    # Create signal chain efficiently
    signal_chain = []

    # Input
    input_obj = p.add_textbox("adc~")
    signal_chain.append(input_obj)

    # Processing chain: (object, outlet feeding the next box). svf~ outlets
    # are low-pass, high-pass, band-pass, notch.
    processors = [
        ("svf~ 100 0.5", 1),  # high-pass
        ("*~ 2.0", 0),
        ("tanh~", 0),
        ("svf~ 5000 0.5", 0),  # low-pass
        ("delay~ 44100 11025", 0),  # samples
        ("*~ 0.7", 0),
    ]

    outlets = [0]  # the source's outlet
    for processor, outlet in processors:
        proc_obj = p.add_textbox(processor)
        signal_chain.append(proc_obj)
        outlets.append(outlet)

    # Output
    output_obj = p.add_textbox("dac~")
    signal_chain.append(output_obj)

    # Connect chain efficiently
    for i in range(len(signal_chain) - 1):
        p.add_line(signal_chain[i], signal_chain[i + 1], outlet=outlets[i])
    p.add_line(signal_chain[-2], output_obj, inlet=1)  # right channel too

    # Single optimization pass
    p.optimize_layout()
    p.save()

    return p


if __name__ == "__main__":
    # Create large patch efficiently
    large_patch = create_large_patch_efficiently()
    print(f"Created large patch with {len(large_patch._boxes)} objects")

    # Process multiple patches
    patch_configs = [
        {
            "filename": f"batch-patch-{i}.maxpat",
            "objects": [
                {"text": f"cycle~ {440 + i * 110}"},
                {"text": "gain~"},
                {"text": "ezdac~"},
            ],
            # (source, destination, outlet, inlet): gain~ feeds both channels
            "lines": [(0, 1, 0, 0), (1, 2, 0, 0), (1, 2, 0, 1)],
        }
        for i in range(5)
    ]

    results = process_many_patches(patch_configs)
    print(f"Processed {len(results)} patches in batch")

    # Create optimized signal chain
    optimized_patch = create_optimized_signal_chain()
    print(f"Created optimized signal chain with {len(optimized_patch._boxes)} objects")
