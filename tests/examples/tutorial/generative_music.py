#!/usr/bin/env python3
"""
Tutorial 4: Generative Music System
====================================

Create a generative music system with multiple patterns and scales.

This example is used in:
- docs/user_guide/tutorial.md
"""

from py2max import Patcher


def create_generative_music():
    """Create a generative music system with multiple patterns."""
    p = Patcher(
        "generative-music.maxpat",
        layout="flow",
        flow_direction="horizontal",
        validate_connections=True,
    )

    # Master clock: the interval (ms) goes to metro's right inlet; its left
    # inlet starts (non-zero) and stops (0) it
    interval = p.add_floatparam("interval", initial=250.0)
    metro = p.add_textbox("metro 250")
    p.add_line(interval, metro, inlet=1)

    # Count ticks 0-7; each voice fires on every 1st, 2nd, 4th or 8th tick
    ticks = p.add_textbox("counter 7")
    p.add_line(metro, ticks)

    # Create 4 pattern generators
    patterns = []
    # MIDI note numbers (C4 = 60); a table holds ints
    scales = [
        [60, 62, 64, 67, 69],  # Pentatonic: C D E G A
        [60, 62, 65, 67, 69, 72],  # Minor pentatonic: C D F G A C
        [60, 64, 65, 67, 71],  # Mysterious: C E F G B
        [60, 61, 65, 66, 68],  # Diminished: C Db F Gb Ab
    ]

    for i, scale in enumerate(scales):
        # Pattern trigger: bang when the tick count is a multiple of 2**i
        division = p.add_textbox(f"% {2**i}")
        on_beat = p.add_textbox("sel 0")
        p.add_line(ticks, division)
        p.add_line(division, on_beat)

        # t b b fires right to left: pick the note, then start the envelope
        trigger = p.add_textbox("t b b")
        p.add_line(on_beat, trigger)

        # Note selection: random index, table lookup, then frequency
        note_selector = p.add_textbox(f"random {len(scale)}")
        table_lookup = p.add_table(f"notes{i}", array=scale)
        to_freq = p.add_textbox("mtof")
        p.add_line(trigger, note_selector, outlet=1)
        p.add_line(note_selector, table_lookup)
        p.add_line(table_lookup, to_freq)

        # Synthesizer voice. adsr~ starts on a non-zero number, not a bang;
        # maxsustain releases it, since nothing sends the 0
        gate = p.add_message("1")
        osc = p.add_textbox("cycle~")
        env = p.add_textbox("adsr~ 10 100 0.3 400 @maxsustain 50")
        voice_gain = p.add_textbox("*~")

        p.add_line(trigger, gate, outlet=0)
        p.add_line(gate, env)
        p.add_line(to_freq, osc)
        p.add_line(osc, voice_gain)
        p.add_line(env, voice_gain, outlet=0, inlet=1)

        # Voice level control
        voice_level = p.add_floatparam(f"voice{i}_level", initial=0.25)
        # the argument is the level until the number box sends one
        voice_mult = p.add_textbox("*~ 0.25")

        p.add_line(voice_gain, voice_mult)
        p.add_line(voice_level, voice_mult, outlet=0, inlet=1)

        patterns.append({"voice": voice_mult, "level": voice_level})

    # Mix all voices: signals into one inlet are summed
    main_mixer = p.add_textbox("+~")
    for pattern in patterns:
        p.add_line(pattern["voice"], main_mixer)

    # Global effects
    reverb = p.add_textbox("comb~ 100 37 1. 0. 0.7")  # feedback comb, a reverb stand-in
    master_gain = p.add_textbox("*~ 0.6")
    master_level = p.add_floatparam("master_level", initial=0.6)
    output = p.add_textbox("ezdac~")

    p.add_line(main_mixer, reverb)
    p.add_line(reverb, master_gain)
    p.add_line(master_level, master_gain, outlet=0, inlet=1)
    p.add_line(master_gain, output)  # left
    p.add_line(master_gain, output, inlet=1)  # right

    # Global controls: non-zero starts the metro, 0 stops it
    start = p.add_message("1")
    stop = p.add_message("0")
    p.add_line(start, metro)
    p.add_line(stop, metro)

    p.optimize_layout()
    p.save()

    return p


if __name__ == "__main__":
    patch = create_generative_music()
    print(f"Created generative music system with {len(patch._boxes)} objects")
    print("Patch saved as 'generative-music.maxpat'")
