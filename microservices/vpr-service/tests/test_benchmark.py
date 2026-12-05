from benchmark_megaloc import load_ground_truth, print_calibration


def test_ground_truth_skips_photos_without_coordinates(tmp_path):
    csv_file = tmp_path / "ground_truth.csv"
    csv_file.write_text("filename,latitude,longitude\n10.jpg,31.6237,-7.9933\n11.jpeg,,\n")

    assert load_ground_truth(csv_file) == {"10.jpg": (31.6237, -7.9933)}


def test_calibration_suggests_a_threshold_between_right_and_wrong(capsys):
    rows = [
        {"score": 0.70, "error_m": 12.0},
        {"score": 0.62, "error_m": 30.0},
        {"score": 0.41, "error_m": 900.0},
    ]

    print_calibration(rows)

    output = capsys.readouterr().out
    assert "Top-1 à moins de 50 m : 2/3" in output
    assert "VPR_NO_MATCH_SCORE=0.52" in output
