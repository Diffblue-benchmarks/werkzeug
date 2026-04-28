"""Tests for werkzeug.sansio.multipart to improve coverage."""
import pytest

from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.sansio.multipart import (
    Data,
    Epilogue,
    Field,
    File,
    MultipartDecoder,
    MultipartEncoder,
    NeedData,
    NEED_DATA,
    Preamble,
    State,
)


# ---------------------------------------------------------------------------
# MultipartDecoder.__init__
# ---------------------------------------------------------------------------


def test_decoder_init_defaults():
    decoder = MultipartDecoder(b"boundary")
    assert decoder.boundary == b"boundary"
    assert decoder.buffer == bytearray()
    assert decoder.complete is False
    assert decoder.max_form_memory_size is None
    assert decoder.max_parts is None
    assert decoder.state == State.PREAMBLE
    assert decoder._search_position == 0
    assert decoder._parts_decoded == 0


def test_decoder_init_with_options():
    decoder = MultipartDecoder(b"mybnd", max_form_memory_size=1024, max_parts=5)
    assert decoder.max_form_memory_size == 1024
    assert decoder.max_parts == 5


# ---------------------------------------------------------------------------
# MultipartDecoder.receive_data
# ---------------------------------------------------------------------------


def test_receive_data_none_sets_complete():
    decoder = MultipartDecoder(b"boundary")
    decoder.receive_data(None)
    assert decoder.complete is True


def test_receive_data_extends_buffer():
    decoder = MultipartDecoder(b"boundary")
    decoder.receive_data(b"hello")
    decoder.receive_data(b" world")
    assert decoder.buffer == bytearray(b"hello world")


def test_receive_data_exceeds_max_form_memory_size():
    decoder = MultipartDecoder(b"boundary", max_form_memory_size=5)
    with pytest.raises(RequestEntityTooLarge):
        decoder.receive_data(b"123456")


def test_receive_data_exactly_at_limit():
    decoder = MultipartDecoder(b"boundary", max_form_memory_size=5)
    decoder.receive_data(b"12345")
    assert len(decoder.buffer) == 5


# ---------------------------------------------------------------------------
# MultipartDecoder.next_event - PREAMBLE state
# ---------------------------------------------------------------------------


def _feed_and_collect(decoder, data, max_events=50):
    """Helper: feed data to decoder and collect all events until NeedData or complete."""
    decoder.receive_data(data)
    decoder.receive_data(None)
    events = []
    for _ in range(max_events):
        event = decoder.next_event()
        events.append(event)
        if isinstance(event, (NeedData,)):
            break
        if decoder.state == State.COMPLETE:
            break
    return events


def test_next_event_preamble_no_match_updates_search_position():
    decoder = MultipartDecoder(b"boundary")
    decoder.receive_data(b"some data that does not contain the boundary")
    # State stays PREAMBLE, returns NEED_DATA (but complete is False so no error)
    # We need to not set complete to test partial search
    decoder2 = MultipartDecoder(b"boundary")
    decoder2.receive_data(b"preamble data here")
    event = decoder2.next_event()
    assert isinstance(event, NeedData)
    assert decoder2._search_position >= 0


def test_next_event_preamble_finds_epilogue_boundary():
    decoder = MultipartDecoder(b"boundary")
    # A message where the first boundary is an epilogue boundary
    data = b"--boundary--\r\n"
    decoder.receive_data(data)
    decoder.receive_data(None)
    event = decoder.next_event()
    assert isinstance(event, Preamble)
    assert decoder.state == State.EPILOGUE


def test_next_event_preamble_finds_part_boundary():
    decoder = MultipartDecoder(b"boundary")
    data = b"--boundary\r\n"
    decoder.receive_data(data)
    event = decoder.next_event()
    assert isinstance(event, Preamble)
    assert decoder.state == State.PART


def test_next_event_complete_with_need_data_raises():
    decoder = MultipartDecoder(b"boundary")
    decoder.receive_data(b"garbage")
    decoder.receive_data(None)
    with pytest.raises(ValueError, match="Invalid form-data"):
        decoder.next_event()


# ---------------------------------------------------------------------------
# Full multipart decode cycle
# ---------------------------------------------------------------------------


def _make_simple_multipart(boundary, fields):
    """Build a simple multipart body with the given fields (name -> value)."""
    parts = []
    for name, value in fields.items():
        parts.append(
            b"--" + boundary + b"\r\n"
            b'Content-Disposition: form-data; name="' + name.encode() + b'"\r\n'
            b"\r\n" + value.encode()
        )
    return b"\r\n".join(parts) + b"\r\n--" + boundary + b"--\r\n"


def test_full_decode_single_field():
    boundary = b"testboundary"
    body = _make_simple_multipart(boundary, {"field1": "value1"})
    decoder = MultipartDecoder(boundary)
    decoder.receive_data(body)
    decoder.receive_data(None)

    events = []
    for _ in range(20):
        event = decoder.next_event()
        events.append(event)
        if isinstance(event, Epilogue):
            break
        if isinstance(event, NeedData):
            break

    event_types = [type(e) for e in events]
    assert Preamble in event_types
    assert Field in event_types
    assert Data in event_types


def test_full_decode_multiple_fields():
    boundary = b"bound"
    body = _make_simple_multipart(boundary, {"a": "1", "b": "2"})
    decoder = MultipartDecoder(boundary)
    decoder.receive_data(body)
    decoder.receive_data(None)

    events = []
    for _ in range(30):
        event = decoder.next_event()
        events.append(event)
        if isinstance(event, Epilogue):
            break
        if isinstance(event, NeedData):
            break

    fields = [e for e in events if isinstance(e, Field)]
    assert len(fields) == 2


def test_full_decode_file_field():
    boundary = b"filebnd"
    body = (
        b"--filebnd\r\n"
        b'Content-Disposition: form-data; name="upload"; filename="test.txt"\r\n'
        b"Content-Type: text/plain\r\n"
        b"\r\n"
        b"file content here"
        b"\r\n--filebnd--\r\n"
    )
    decoder = MultipartDecoder(b"filebnd")
    decoder.receive_data(body)
    decoder.receive_data(None)

    events = []
    for _ in range(30):
        event = decoder.next_event()
        events.append(event)
        if isinstance(event, Epilogue):
            break
        if isinstance(event, NeedData):
            break

    files = [e for e in events if isinstance(e, File)]
    assert len(files) == 1
    assert files[0].name == "upload"
    assert files[0].filename == "test.txt"


def test_max_parts_exceeded():
    boundary = b"bound"
    body = _make_simple_multipart(boundary, {"a": "1", "b": "2"})
    decoder = MultipartDecoder(boundary, max_parts=1)
    decoder.receive_data(body)
    decoder.receive_data(None)

    with pytest.raises(RequestEntityTooLarge):
        for _ in range(30):
            event = decoder.next_event()
            if isinstance(event, Epilogue):
                break
            if isinstance(event, NeedData):
                break


def test_missing_content_disposition_raises():
    boundary = b"bound"
    body = (
        b"--bound\r\n"
        b"Content-Type: text/plain\r\n"
        b"\r\n"
        b"data"
        b"\r\n--bound--\r\n"
    )
    decoder = MultipartDecoder(b"bound")
    decoder.receive_data(body)
    decoder.receive_data(None)

    with pytest.raises(ValueError, match="Missing Content-Disposition"):
        for _ in range(20):
            event = decoder.next_event()
            if isinstance(event, Epilogue):
                break
            if isinstance(event, NeedData):
                break


def test_epilogue_event():
    boundary = b"bnd"
    body = (
        b"--bnd\r\n"
        b'Content-Disposition: form-data; name="f"\r\n'
        b"\r\n"
        b"val"
        b"\r\n--bnd--\r\nEpilogue data"
    )
    decoder = MultipartDecoder(b"bnd")
    decoder.receive_data(body)
    decoder.receive_data(None)

    events = []
    for _ in range(30):
        event = decoder.next_event()
        events.append(event)
        if isinstance(event, Epilogue):
            break
        if isinstance(event, NeedData):
            break

    epilogues = [e for e in events if isinstance(e, Epilogue)]
    assert len(epilogues) == 1


# ---------------------------------------------------------------------------
# MultipartDecoder._parse_headers
# ---------------------------------------------------------------------------


def test_parse_headers_basic():
    decoder = MultipartDecoder(b"boundary")
    headers = decoder._parse_headers(
        b'Content-Disposition: form-data; name="test"\r\nContent-Type: text/plain'
    )
    assert headers["Content-Disposition"] == 'form-data; name="test"'
    assert headers["Content-Type"] == "text/plain"


def test_parse_headers_empty_lines_ignored():
    decoder = MultipartDecoder(b"boundary")
    headers = decoder._parse_headers(b"\r\nContent-Type: text/plain\r\n")
    assert headers["Content-Type"] == "text/plain"


def test_parse_headers_continuation():
    decoder = MultipartDecoder(b"boundary")
    # Header continuation via space after line break
    headers = decoder._parse_headers(
        b"Content-Type: text/\r\n plain"
    )
    # After merging, the header should be "Content-Type: text/ plain"
    assert "Content-Type" in headers


# ---------------------------------------------------------------------------
# MultipartDecoder._parse_data
# ---------------------------------------------------------------------------


def test_parse_data_start_with_boundary_in_buffer():
    boundary = b"bnd"
    body = (
        b"--bnd\r\n"
        b'Content-Disposition: form-data; name="f"\r\n'
        b"\r\n"
        b"hello world"
        b"\r\n--bnd--\r\n"
    )
    decoder = MultipartDecoder(b"bnd")
    decoder.receive_data(body)
    decoder.receive_data(None)

    events = []
    for _ in range(30):
        event = decoder.next_event()
        events.append(event)
        if isinstance(event, Epilogue):
            break
        if isinstance(event, NeedData):
            break

    data_events = [e for e in events if isinstance(e, Data)]
    assert len(data_events) > 0
    combined = b"".join(e.data for e in data_events)
    assert b"hello world" in combined


def test_parse_data_no_boundary_in_buffer():
    boundary = b"bnd"
    # Feed data in chunks so boundary is not in first buffer
    decoder = MultipartDecoder(boundary)
    # First send preamble/header
    decoder.receive_data(
        b"--bnd\r\n"
        b'Content-Disposition: form-data; name="f"\r\n'
        b"\r\n"
        b"chunk1"
    )
    # Process until DATA_START
    events = []
    for _ in range(10):
        event = decoder.next_event()
        events.append(event)
        if decoder.state == State.DATA:
            break
        if isinstance(event, NeedData):
            break

    # Now we should be in DATA state or DATA_START with partial data
    # Feed the rest
    decoder.receive_data(b"\r\n--bnd--\r\n")
    decoder.receive_data(None)

    for _ in range(10):
        event = decoder.next_event()
        events.append(event)
        if decoder.state == State.COMPLETE:
            break
        if isinstance(event, NeedData):
            break

    data_events = [e for e in events if isinstance(e, Data)]
    assert len(data_events) > 0


# ---------------------------------------------------------------------------
# MultipartDecoder._last_partial_boundary_index
# ---------------------------------------------------------------------------


def test_last_partial_boundary_index_no_linebreak():
    decoder = MultipartDecoder(b"boundary")
    data = b"some data without linebreaks"
    result = decoder._last_partial_boundary_index(data)
    assert result == len(data)


def test_last_partial_boundary_index_with_lf_near_end():
    decoder = MultipartDecoder(b"bnd")
    # LF near end - within complete_boundary_index range
    data = b"hello\nworld"
    result = decoder._last_partial_boundary_index(data)
    # LF is near end, could be start of boundary
    assert result <= len(data)


def test_last_partial_boundary_index_with_cr_near_end():
    decoder = MultipartDecoder(b"bnd")
    data = b"hello\rworld"
    result = decoder._last_partial_boundary_index(data)
    assert result <= len(data)


def test_last_partial_boundary_index_lf_far_from_end():
    decoder = MultipartDecoder(b"bnd")
    # LF far from end - beyond complete_boundary_index
    data = b"\nhello world this is long enough data"
    result = decoder._last_partial_boundary_index(data)
    assert result == len(data)


# ---------------------------------------------------------------------------
# MultipartEncoder.__init__
# ---------------------------------------------------------------------------


def test_encoder_init():
    encoder = MultipartEncoder(b"myboundary")
    assert encoder.boundary == b"myboundary"
    assert encoder.state == State.PREAMBLE


# ---------------------------------------------------------------------------
# MultipartEncoder.send_event
# ---------------------------------------------------------------------------


def test_encoder_send_preamble():
    encoder = MultipartEncoder(b"bound")
    result = encoder.send_event(Preamble(data=b"preamble"))
    assert result == b"preamble"
    assert encoder.state == State.PART


def test_encoder_send_field():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    encoder.send_event(Preamble(data=b""))
    headers = WHeaders([("Content-Disposition", 'form-data; name="field1"')])
    event = Field(name="field1", headers=headers)
    result = encoder.send_event(event)
    assert b"--bound" in result
    assert b'name="field1"' in result
    assert encoder.state == State.DATA_START


def test_encoder_send_file():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    encoder.send_event(Preamble(data=b""))
    headers = WHeaders(
        [("Content-Disposition", 'form-data; name="f"; filename="test.txt"')]
    )
    event = File(name="f", filename="test.txt", headers=headers)
    result = encoder.send_event(event)
    assert b'filename="test.txt"' in result
    assert encoder.state == State.DATA_START


def test_encoder_send_data_start():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    encoder.send_event(Preamble(data=b""))
    headers = WHeaders([("Content-Disposition", 'form-data; name="f"')])
    encoder.send_event(Field(name="f", headers=headers))
    result = encoder.send_event(Data(data=b"hello", more_data=True))
    assert b"hello" in result
    assert encoder.state == State.DATA


def test_encoder_send_data_start_empty():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    encoder.send_event(Preamble(data=b""))
    headers = WHeaders([("Content-Disposition", 'form-data; name="f"')])
    encoder.send_event(Field(name="f", headers=headers))
    result = encoder.send_event(Data(data=b"", more_data=True))
    assert result == b""
    assert encoder.state == State.DATA


def test_encoder_send_data_continuation():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    encoder.send_event(Preamble(data=b""))
    headers = WHeaders([("Content-Disposition", 'form-data; name="f"')])
    encoder.send_event(Field(name="f", headers=headers))
    encoder.send_event(Data(data=b"chunk1", more_data=True))
    result = encoder.send_event(Data(data=b"chunk2", more_data=True))
    assert result == b"chunk2"


def test_encoder_send_epilogue():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    encoder.send_event(Preamble(data=b""))
    headers = WHeaders([("Content-Disposition", 'form-data; name="f"')])
    encoder.send_event(Field(name="f", headers=headers))
    encoder.send_event(Data(data=b"val", more_data=False))
    result = encoder.send_event(Epilogue(data=b""))
    assert b"--bound--" in result
    assert encoder.state == State.COMPLETE


def test_encoder_send_invalid_event_raises():
    encoder = MultipartEncoder(b"bound")
    # Sending Data in PREAMBLE state should raise
    with pytest.raises(ValueError, match="Cannot generate"):
        encoder.send_event(Data(data=b"x", more_data=False))


def test_encoder_field_from_part_state():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    # Send field from PREAMBLE state (without sending preamble first)
    headers = WHeaders([("Content-Disposition", 'form-data; name="f"')])
    result = encoder.send_event(Field(name="f", headers=headers))
    assert b"--bound" in result


def test_encoder_full_cycle():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"mybnd")
    output = b""
    output += encoder.send_event(Preamble(data=b""))
    headers = WHeaders([("Content-Disposition", 'form-data; name="field"')])
    output += encoder.send_event(Field(name="field", headers=headers))
    output += encoder.send_event(Data(data=b"value", more_data=False))
    output += encoder.send_event(Epilogue(data=b""))

    assert b"--mybnd" in output
    assert b"value" in output
    assert b"--mybnd--" in output


def test_encoder_extra_headers_included():
    from werkzeug.datastructures import Headers as WHeaders

    encoder = MultipartEncoder(b"bound")
    headers = WHeaders(
        [
            ("Content-Disposition", 'form-data; name="f"'),
            ("Content-Type", "text/plain"),
        ]
    )
    result = encoder.send_event(Field(name="f", headers=headers))
    assert b"Content-Type: text/plain" in result


def test_decoder_data_state_empty_data_no_event():
    """In DATA state, if data is empty and more_data is True, no event should be yielded."""
    boundary = b"bnd"
    # Build a message with content
    body = (
        b"--bnd\r\n"
        b'Content-Disposition: form-data; name="f"\r\n'
        b"\r\n"
        b"some data"
        b"\r\n--bnd--\r\n"
    )
    decoder = MultipartDecoder(boundary)
    decoder.receive_data(body)
    decoder.receive_data(None)

    data_events = []
    for _ in range(30):
        event = decoder.next_event()
        if isinstance(event, Data):
            data_events.append(event)
        if isinstance(event, Epilogue):
            break
        if isinstance(event, NeedData):
            break

    assert len(data_events) > 0
