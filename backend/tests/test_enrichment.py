import numpy as np

from tests.zone_fixtures import make_track
from workers.cv_worker.analyzer import FrameAnalysis
from workers.cv_worker.detector import Detection
from workers.cv_worker.enrichment import apply_enrichment
from workers.cv_worker.tracker import TrackSnapshot
from workers.cv_worker.weapon_detector import WeaponDetection


def snapshot(*tracks) -> TrackSnapshot:
    return TrackSnapshot(timestamp=0.0, tracked=list(tracks))


def weapon(name="firearm", confidence=0.8, bbox=(140.0, 140.0, 160.0, 160.0)):
    return WeaponDetection(class_name=name, confidence=confidence, bbox=bbox)


def fall(confidence=0.8, bbox=(140.0, 140.0, 160.0, 160.0)):
    return Detection(
        bbox=bbox, confidence=confidence, class_id=0, class_name="fallen"
    )


class TestWeaponAssociation:
    def test_weapon_centered_on_person_is_attached(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        analysis = FrameAnalysis(weapons=[weapon()], weapons_checked=True)

        apply_enrichment(snapshot(track), analysis)

        assert track.weapon_detected is True
        assert track.weapon_confidence == 0.8

    def test_weapon_center_outside_the_person_is_not_attached(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        analysis = FrameAnalysis(
            weapons=[weapon(bbox=(210.0, 150.0, 230.0, 170.0))],
            weapons_checked=True,
        )

        apply_enrichment(snapshot(track), analysis)

        assert track.weapon_detected is False
        assert track.weapon_confidence == 0.0

    def test_strongest_associated_weapon_wins(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        analysis = FrameAnalysis(
            weapons=[
                weapon("melee_weapon", 0.4),
                weapon("firearm", 0.9),
            ],
            weapons_checked=True,
        )

        apply_enrichment(snapshot(track), analysis)

        assert track.weapon_confidence == 0.9

    def test_flags_do_not_leak_between_frames(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        apply_enrichment(
            snapshot(track), FrameAnalysis(weapons=[weapon()], weapons_checked=True)
        )
        assert track.weapon_detected is True

        apply_enrichment(snapshot(track), FrameAnalysis())

        assert track.weapon_detected is False
        assert track.weapon_confidence == 0.0


class TestViolenceEnrichment:
    def test_violence_marks_every_active_track(self):
        first = make_track(1)
        second = make_track(2, bbox=(300.0, 100.0, 400.0, 300.0))

        apply_enrichment(snapshot(first, second), FrameAnalysis(violence=True))

        assert first.violence_detected is True
        assert second.violence_detected is True

    def test_no_violence_leaves_tracks_clear(self):
        track = make_track()

        apply_enrichment(snapshot(track), FrameAnalysis(violence=False))

        assert track.violence_detected is False

    def test_violence_checked_flag_is_copied(self):
        track = make_track()

        apply_enrichment(
            snapshot(track), FrameAnalysis(violence=False, violence_checked=True)
        )
        assert track.violence_checked is True

        apply_enrichment(snapshot(track), FrameAnalysis())
        assert track.violence_checked is False


def keypoints(
    nose,
    *,
    left_shoulder=(0.0, 0.0),
    right_shoulder=(0.0, 0.0),
    left_hip=(0.0, 0.0),
    right_hip=(0.0, 0.0),
    left_knee=(0.0, 0.0),
    right_knee=(0.0, 0.0),
    left_ankle=(0.0, 0.0),
    right_ankle=(0.0, 0.0),
) -> np.ndarray:
    pose = np.zeros((1, 17, 2), dtype=np.float32)
    joints = {
        0: nose,
        5: left_shoulder,
        6: right_shoulder,
        11: left_hip,
        12: right_hip,
        13: left_knee,
        14: right_knee,
        15: left_ankle,
        16: right_ankle,
    }
    for index, point in joints.items():
        pose[0][index] = point
    return pose


class TestPoseFallEnrichment:
    def test_horizontal_skeleton_with_head_at_ankle_height_is_fallen(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 450.0))
        pose = keypoints(
            nose=(150.0, 400.0),
            left_shoulder=(130.0, 390.0),
            right_shoulder=(150.0, 390.0),
            left_hip=(150.0, 395.0),
            right_hip=(170.0, 395.0),
            left_knee=(160.0, 400.0),
            right_knee=(180.0, 400.0),
            left_ankle=(170.0, 405.0),
            right_ankle=(190.0, 405.0),
        )

        apply_enrichment(snapshot(track), FrameAnalysis(pose_keypoints=pose))

        assert track.pose_checked is True
        assert track.pose_fall_detected is True
        assert track.fall_detected is True
        assert track.fall_confidence == 0.0

    def test_standing_skeleton_is_not_fallen(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 450.0))
        pose = keypoints(
            nose=(150.0, 150.0),
            left_shoulder=(140.0, 200.0),
            right_shoulder=(160.0, 200.0),
            left_hip=(140.0, 300.0),
            right_hip=(160.0, 300.0),
            left_knee=(140.0, 380.0),
            right_knee=(160.0, 380.0),
            left_ankle=(140.0, 420.0),
            right_ankle=(160.0, 420.0),
        )

        apply_enrichment(snapshot(track), FrameAnalysis(pose_keypoints=pose))

        assert track.pose_checked is True
        assert track.pose_fall_detected is False
        assert track.fall_detected is False

    def test_skeleton_outside_the_box_is_ignored(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 450.0))
        pose = keypoints(
            nose=(500.0, 400.0),
            left_ankle=(500.0, 405.0),
            right_ankle=(500.0, 405.0),
        )

        apply_enrichment(snapshot(track), FrameAnalysis(pose_keypoints=pose))

        assert track.pose_checked is False
        assert track.fall_detected is False

    def test_skeleton_without_ankles_is_not_fallen(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 450.0))
        pose = keypoints(
            nose=(150.0, 400.0),
            left_shoulder=(130.0, 390.0),
            right_shoulder=(150.0, 390.0),
            left_hip=(150.0, 395.0),
            right_hip=(170.0, 395.0),
        )

        apply_enrichment(snapshot(track), FrameAnalysis(pose_keypoints=pose))

        assert track.pose_checked is True
        assert track.fall_detected is False

    def test_implausible_skeleton_from_weapon_closeup_is_not_fallen(self):
        track = make_track(bbox=(0.0, 1000.0, 1400.0, 2800.0))
        pose = keypoints(
            nose=(188.8, 1930.8),
            left_shoulder=(164.5, 2185.1),
            right_shoulder=(79.8, 2225.2),
            left_hip=(254.9, 3005.6),
            right_hip=(145.4, 3050.0),
            left_knee=(352.9, 2889.7),
            right_knee=(310.0, 2971.5),
            left_ankle=(291.3, 2687.0),
            right_ankle=(306.9, 2753.8),
        )

        apply_enrichment(snapshot(track), FrameAnalysis(pose_keypoints=pose))

        assert track.pose_checked is True
        assert track.pose_fall_detected is False
        assert track.fall_detected is False

class TestFallAssociation:
    def test_fall_centered_on_person_is_attached(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        analysis = FrameAnalysis(falls=[fall()])

        apply_enrichment(snapshot(track), analysis)

        assert track.fall_detected is True
        assert track.fall_confidence == 0.8

    def test_fall_center_outside_the_person_is_not_attached(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        analysis = FrameAnalysis(falls=[fall(bbox=(210.0, 150.0, 230.0, 170.0))])

        apply_enrichment(snapshot(track), analysis)

        assert track.fall_detected is False

    def test_fall_flag_clears_next_frame(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        apply_enrichment(snapshot(track), FrameAnalysis(falls=[fall()]))
        assert track.fall_detected is True

        apply_enrichment(snapshot(track), FrameAnalysis())

        assert track.fall_detected is False
        assert track.fall_confidence == 0.0

    def test_overlapping_fall_attaches_even_if_center_misses_person(self):
        # Lying fall box can be larger/shifted so its center sits just outside
        # a tight person box; IoU should still associate them.
        track = make_track(bbox=(100.0, 150.0, 160.0, 250.0))
        analysis = FrameAnalysis(
            falls=[fall(confidence=0.75, bbox=(90.0, 140.0, 250.0, 260.0))]
        )
        # fall center x=170 is outside the person box (x2=160)

        apply_enrichment(snapshot(track), analysis)

        assert track.fall_detected is True
        assert track.fall_confidence == 0.75

    def test_strong_orphan_fall_seeds_when_person_det_overlaps(self):
        # Tracker dropout: person det + strong fall, but no track yet.
        snap = snapshot()
        person = Detection(
            bbox=(410.0, 146.0, 503.0, 240.0),
            confidence=0.38,
            class_id=0,
            class_name="person",
        )
        analysis = FrameAnalysis(
            persons=[person],
            falls=[fall(confidence=0.73, bbox=(380.0, 150.0, 505.0, 240.0))],
        )

        apply_enrichment(snap, analysis)

        assert len(snap.tracked) == 1
        seeded = snap.tracked[0]
        assert seeded.tracker_id < 0
        assert seeded.fall_detected is True
        assert seeded.fall_confidence == 0.73

    def test_strong_orphan_fall_without_person_det_does_not_seed(self):
        snap = snapshot()
        apply_enrichment(
            snap,
            FrameAnalysis(falls=[fall(confidence=0.73, bbox=(380.0, 150.0, 505.0, 240.0))]),
        )
        assert snap.tracked == []

    def test_weak_orphan_fall_does_not_seed_track(self):
        snap = snapshot()
        person = Detection(
            bbox=(410.0, 146.0, 503.0, 240.0),
            confidence=0.38,
            class_id=0,
            class_name="person",
        )
        apply_enrichment(
            snap,
            FrameAnalysis(
                persons=[person],
                falls=[fall(confidence=0.45, bbox=(380.0, 150.0, 505.0, 240.0))],
            ),
        )
        assert snap.tracked == []

    def test_upright_pose_blocks_orphan_fall_seed(self):
        snap = snapshot()
        # Nose must sit inside the fall box so posture is evaluated on it.
        fall_box = (120.0, 140.0, 180.0, 280.0)
        person = Detection(
            bbox=(100.0, 100.0, 200.0, 300.0),
            confidence=0.9,
            class_id=0,
            class_name="person",
        )
        pose = np.zeros((1, 17, 2), dtype=np.float32)
        pose[0][0] = (150.0, 155.0)  # nose inside fall box
        pose[0][5] = (140.0, 170.0)
        pose[0][6] = (160.0, 170.0)
        pose[0][11] = (140.0, 210.0)
        pose[0][12] = (160.0, 210.0)
        pose[0][13] = (140.0, 245.0)
        pose[0][14] = (160.0, 245.0)
        pose[0][15] = (140.0, 270.0)
        pose[0][16] = (160.0, 270.0)
        apply_enrichment(
            snap,
            FrameAnalysis(
                persons=[person],
                falls=[fall(confidence=0.8, bbox=fall_box)],
                pose_keypoints=pose,
            ),
        )
        assert snap.tracked == []

    def test_strong_fall_already_on_track_does_not_duplicate(self):
        track = make_track(bbox=(100.0, 100.0, 200.0, 300.0))
        snap = snapshot(track)
        apply_enrichment(snap, FrameAnalysis(falls=[fall(confidence=0.8)]))
        assert len(snap.tracked) == 1
        assert track.fall_detected is True
