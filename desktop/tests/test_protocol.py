import unittest

from app.communication.protocol import (
    AckEvent,
    ButtonEvent,
    ErrorEvent,
    LineDecoder,
    PageCountEvent,
    PageEvent,
    PongEvent,
    ReadyEvent,
    UnknownEvent,
    encode_page,
    encode_pages,
    encode_set,
    encode_sync,
    parse_line,
)
from app.config.model import MAX_PAGES


class LineDecoderTests(unittest.TestCase):
    def test_splits_on_newline_and_strips_cr(self):
        decoder = LineDecoder()
        self.assertEqual(decoder.feed(b"READY\r\nBTN|1|DOWN\n"), ["READY", "BTN|1|DOWN"])

    def test_partial_line_is_buffered(self):
        decoder = LineDecoder()
        self.assertEqual(decoder.feed(b"BTN|2|D"), [])
        self.assertEqual(decoder.feed(b"OWN\n"), ["BTN|2|DOWN"])

    def test_overlong_line_is_dropped_not_truncated(self):
        decoder = LineDecoder(max_line=16)
        self.assertEqual(decoder.feed(b"A" * 40 + b"\n"), [])
        self.assertEqual(decoder.dropped, 1)
        self.assertEqual(decoder.feed(b"READY\n"), ["READY"])

    def test_binary_garbage_is_dropped(self):
        decoder = LineDecoder()
        self.assertEqual(decoder.feed(b"\x00\xff\xfe\nREADY\n"), ["READY"])

    def test_empty_lines_ignored(self):
        decoder = LineDecoder()
        self.assertEqual(decoder.feed(b"\n\n\r\n"), [])


class ParseTests(unittest.TestCase):
    def test_ready_with_identity(self):
        event = parse_line("READY|1.0.0|24|4")
        self.assertIsInstance(event, ReadyEvent)
        self.assertEqual((event.firmware, event.buttons, event.pages), ("1.0.0", 24, 4))

    def test_bare_ready_is_accepted(self):
        event = parse_line("READY")
        self.assertIsInstance(event, ReadyEvent)
        self.assertEqual(event.buttons, 24)

    def test_button_events(self):
        down = parse_line("BTN|24|DOWN")
        up = parse_line("BTN|1|UP")
        self.assertEqual(down, ButtonEvent(24, True))
        self.assertEqual(up, ButtonEvent(1, False))

    def test_button_out_of_range_rejected(self):
        self.assertIsInstance(parse_line("BTN|25|DOWN"), UnknownEvent)
        self.assertIsInstance(parse_line("BTN|0|UP"), UnknownEvent)

    def test_button_bad_state_rejected(self):
        self.assertIsInstance(parse_line("BTN|1|SIDEWAYS"), UnknownEvent)

    def test_page_events(self):
        self.assertEqual(parse_line("PAGE|3"), PageEvent(3))
        self.assertEqual(parse_line(f"PAGE|{MAX_PAGES}"), PageEvent(MAX_PAGES))
        self.assertIsInstance(parse_line(f"PAGE|{MAX_PAGES + 1}"), UnknownEvent)

    def test_page_count_event(self):
        self.assertEqual(parse_line("PAGES|7"), PageCountEvent(7))
        self.assertIsInstance(parse_line("PAGES|0"), UnknownEvent)
        self.assertIsInstance(parse_line(f"PAGES|{MAX_PAGES + 1}"), UnknownEvent)

    def test_ack_old_and_new(self):
        self.assertEqual(parse_line("ACK|7"), AckEvent("SET", 7))
        self.assertEqual(parse_line("ACK|SET|7"), AckEvent("SET", 7))

    def test_error_and_pong(self):
        self.assertEqual(parse_line("ERR|BUFFER|too long"), ErrorEvent("BUFFER", "too long"))
        self.assertEqual(parse_line("PONG|1234"), PongEvent(1234))
        self.assertEqual(parse_line("PONG"), PongEvent(0))

    def test_garbage_is_unknown(self):
        self.assertIsInstance(parse_line("hello"), UnknownEvent)


class EncodeTests(unittest.TestCase):
    def test_encode_set_sanitises(self):
        self.assertEqual(encode_set(1, "Fire|Ball", "#ff0000"), "SET|1|Fire/Ball|FF0000")

    def test_encode_set_truncates_label(self):
        line = encode_set(2, "A" * 40, "00FF00")
        self.assertEqual(line, "SET|2|" + "A" * 12 + "|00FF00")

    def test_encode_set_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            encode_set(0, "x", "FF0000")
        with self.assertRaises(ValueError):
            encode_set(1, "x", "red")

    def test_encode_page_and_sync(self):
        self.assertEqual(encode_page(4), "PAGE|4")
        self.assertEqual(encode_sync(), "SYNC")
        with self.assertRaises(ValueError):
            encode_page(MAX_PAGES + 1)

    def test_encode_pages(self):
        self.assertEqual(encode_pages(1), "PAGES|1")
        self.assertEqual(encode_pages(MAX_PAGES), f"PAGES|{MAX_PAGES}")
        with self.assertRaises(ValueError):
            encode_pages(0)
        with self.assertRaises(ValueError):
            encode_pages(MAX_PAGES + 1)

    def test_encoded_lines_fit_protocol_limit(self):
        self.assertLessEqual(len(encode_set(24, "B" * 12, "FFFFFF")), 96)

    def test_action_lands_in_the_seventh_field(self):
        # The firmware splits SET into exactly 7 fields and reads the action from
        # field 7. A text colour plus an action used to emit 9 fields, pushing the
        # action out of range so the panel never opened its slider.
        line = encode_set(6, "VOLUME", "FFFFFF", "", 0, "000000", "volume")
        fields = line.split("|")
        self.assertEqual(len(fields), 8, line)  # "SET" plus 7 fields
        self.assertEqual(fields[7], "1", line)

    def test_action_without_text_colour_keeps_seven_fields(self):
        line = encode_set(5, "MUTE", "315A86", "", 0, "", "controller")
        fields = line.split("|")
        self.assertEqual(len(fields), 8, line)
        self.assertEqual(fields[7], "0", line)

    def test_action_with_icon_keeps_seven_fields(self):
        line = encode_set(6, "VOL", "FFFFFF", "\U0001F50A", 1, "000000", "volume")
        fields = line.split("|")
        self.assertEqual(len(fields), 8, line)
        self.assertEqual(fields[7], "1", line)

    def test_plain_button_stays_three_fields(self):
        # Firmware that predates icons and actions must keep parsing this.
        self.assertEqual(encode_set(1, "A", "112233"), "SET|1|A|112233")


if __name__ == "__main__":
    unittest.main()
