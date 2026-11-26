from mrf.ingest.dictionary import parse_entry


def test_codes_ranges_runs_and_same_as():
    pay = parse_entry(
        "integer", "-2 = no use; -1 = paid; 0 = revolving; 1 to 9 = months of delay. Codes -2 and 0 vary", {}
    )
    assert pay.codes == [-2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert parse_entry("integer", "Same codes as PAY_0", {"PAY_0": pay}).codes == pay.codes
    edu = parse_entry("integer", "1 = graduate; 2 = university; 0, 5, 6 = not defined", {})
    assert edu.codes == [0, 1, 2, 5, 6]
    sav = parse_entry(
        "integer",
        "1 = none; 2 = < 100 DM; 3 = 100 <= ... < 500 DM; 4 = 500 <= ... < 1000 DM; 5 = >= 1000 DM",
        {},
    )
    assert sav.codes == [1, 2, 3, 4, 5]
    age = parse_entry("integer", "21 to 79", {})
    assert (age.min, age.max) == (21.0, 79.0)
    assert parse_entry("integer", "4-72", {}).max == 72.0
    assert parse_entry("integer", "0 or more", {}).min == 0.0


def test_string_codes_only_for_short_tokens():
    assert parse_entry("string", "DEV; HOLDOUT; OOT. OOT is synthetic", {}).codes == ["DEV", "HOLDOUT", "OOT"]
    assert parse_entry("string", "2004-07 to 2005-06 for DEV; 2005-07 to 2005-09 for OOT", {}).codes is None
    assert parse_entry("float", "real number", {}).codes is None
