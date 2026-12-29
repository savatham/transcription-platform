from app.modules.transcripts.speakers import Speaker, Speakers


def test_a_single_speaker_is_only_shown_with_a_name() -> None:
    alone = Speakers(1, [Speaker(1, None)])

    assert alone.labels() == {1: ""}
    assert alone.renamed({1: "Anna"}).labels() == {1: "Anna"}
    assert Speakers(1, [Speaker(1, None), Speaker(2, "Bo")]).labels() == {1: "Speaker 1", 2: "Bo"}
