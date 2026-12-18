// The Python runner prepends the exact visit_lines example from text-and-io.md.
// Compare observable records with the standard iterator, including delimiters.
use std::io::{BufReader, Cursor, ErrorKind};

fn compare(data: &[u8], chunk: usize) {
    let want = Cursor::new(data)
        .lines()
        .collect::<io::Result<Vec<_>>>()
        .unwrap();
    let mut got = Vec::new();
    let reader = BufReader::with_capacity(chunk, Cursor::new(data));
    visit_lines(reader, |text| {
        got.push(text.to_owned());
        Ok(())
    })
    .unwrap();
    assert_eq!(got, want);
}

#[test]
fn standard_terminators_and_trailing_space() {
    for data in ["", "\n", "a\n\n", "\r\n", "a \t\r\nb  \nc\r", "a\r\r\n"] {
        compare(data.as_bytes(), 2);
    }
}

#[test]
fn utf8_and_crlf_split_across_reads() {
    for chunk in 1..=8 {
        compare("café\r\n漢字\nno final newline".as_bytes(), chunk);
    }
}

#[test]
fn invalid_text_does_not_publish_a_partial_record() {
    let mut accepted = Vec::new();
    let err = visit_lines(Cursor::new(b"ok\nbad\xff\n"), |line| {
        accepted.push(line.to_owned());
        Ok(())
    })
    .unwrap_err();
    assert_eq!(err.kind(), ErrorKind::InvalidData);
    assert_eq!(accepted, vec![String::from("ok")]);
}

#[test]
fn consumer_failure_leaves_the_next_line_unread() {
    let mut reader = Cursor::new(b"one\ntwo\n");
    let err = visit_lines(&mut reader, |_| Err(io::Error::other("stop"))).unwrap_err();
    assert_eq!(err.kind(), ErrorKind::Other);
    assert_eq!(reader.position(), 4);
}
