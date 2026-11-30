#!/usr/bin/env python3
"""视频智能分镜的测试。

单元测试只依赖标准库；集成测试需要 ffmpeg + PySceneDetect，
缺少任一依赖时会自动跳过。
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SCRIPT = SCRIPTS / "detect_scenes.py"
sys.path.insert(0, str(SCRIPTS))

import detect_scenes  # noqa: E402
import scene_split  # noqa: E402


def tools_available():
    if not shutil.which("ffmpeg"):
        return False
    try:
        command = scene_split.find_scenedetect()
    except scene_split.SceneSplitError:
        return False
    if not command:
        return False
    return bool(scene_split.get_scenedetect_version(command))


def make_color_video(path, colors, seconds=3, size="320x240", fps=30):
    """用 ffmpeg 生成由纯色片段拼接的测试视频。"""
    inputs = []
    for color in colors:
        inputs += [
            "-f", "lavfi",
            "-i", f"color=c={color}:s={size}:d={seconds}:r={fps}",
        ]
    concat = "".join(f"[{index}:v]" for index in range(len(colors)))
    concat += f"concat=n={len(colors)}:v=1:a=0[v]"
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        *inputs,
        "-filter_complex", concat,
        "-map", "[v]",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-y", str(path),
    ]
    subprocess.run(command, check=True, capture_output=True, timeout=120)


def run_script(*args, timeout=300):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class UnitTest(unittest.TestCase):
    def test_timecode_to_seconds(self):
        self.assertAlmostEqual(
            scene_split.timecode_to_seconds("00:00:03.000"), 3.0
        )
        self.assertAlmostEqual(
            scene_split.timecode_to_seconds("01:02:03.500"), 3723.5
        )
        self.assertIsNone(scene_split.timecode_to_seconds("not-a-time"))

    def test_validate_threshold(self):
        scene_split.validate_threshold(1)
        scene_split.validate_threshold(27)
        scene_split.validate_threshold(254)
        for value in (0, 255, -1):
            with self.assertRaises(scene_split.SceneSplitError) as context:
                scene_split.validate_threshold(value)
            self.assertEqual(
                context.exception.code,
                scene_split.CODE_PARAM_VALIDATION_FAILED,
            )

    def test_build_command_matches_reference(self):
        command = scene_split.build_scenedetect_command(
            ["scenedetect"],
            Path("/tmp/video.mp4"),
            scene_split.DEFAULT_THRESHOLD,
            Path("/tmp/out"),
        )
        self.assertIn("detect-content", command)
        self.assertEqual(
            command[command.index("--threshold") + 1],
            str(scene_split.DEFAULT_THRESHOLD),
        )
        self.assertEqual(command[command.index("--min-scene-len") + 1], "2")
        self.assertIn("split-video", command)
        self.assertIn("-q", command)

    def test_parse_scene_csv(self):
        content = (
            "Timecode List:,00:00:03.000,00:00:06.000\n"
            "Scene Number,Start Frame,Start Timecode,Start Time (seconds),"
            "End Frame,End Timecode,End Time (seconds),Length (frames),"
            "Length (timecode),Length (seconds)\n"
            "1,1,00:00:00.000,0.000,90,00:00:03.000,3.000,90,00:00:03.000,3.000\n"
            "2,91,00:00:03.000,3.000,180,00:00:06.000,6.000,90,00:00:03.000,3.000\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            csv_path = Path(directory) / "scenes.csv"
            csv_path.write_text(content, encoding="utf-8")
            scenes = scene_split.parse_scene_csv(csv_path)
        self.assertEqual(len(scenes), 2)
        self.assertEqual(scenes[0]["scene_number"], 1)
        self.assertAlmostEqual(scenes[0]["start_time"], 0.0)
        self.assertAlmostEqual(scenes[1]["end_time"], 6.0)
        self.assertAlmostEqual(scenes[1]["duration"], 3.0)

    def test_format_seconds(self):
        self.assertEqual(scene_split.format_seconds(3.0), "00:00:03.000")
        self.assertEqual(scene_split.format_seconds(None), "-")

    def test_file_url_rejected(self):
        with self.assertRaises(scene_split.SceneSplitError) as context:
            detect_scenes.resolve_video_path("file:///tmp/video.mp4")
        self.assertEqual(
            context.exception.code,
            scene_split.CODE_PARAM_VALIDATION_FAILED,
        )


@unittest.skipUnless(tools_available(), "需要 ffmpeg + PySceneDetect")
class IntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.base = Path(cls.temp_dir.name)
        cls.video = cls.base / "三色 测试.mp4"
        make_color_video(cls.video, ["red", "green", "blue"])

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def test_split_three_scenes(self):
        output = self.base / "out_three"
        completed = run_script(
            str(self.video), "--output", str(output), "--json"
        )
        self.assertEqual(
            completed.returncode,
            0,
            msg=f"{completed.stdout}\n{completed.stderr}",
        )
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["code"], 0)
        self.assertEqual(payload["message"], "success")
        data = payload["data"]
        self.assertEqual(data["scene_count"], 3)
        self.assertEqual(data["threshold"], 27)
        self.assertEqual(data["min_scene_len_frames"], 2)
        self.assertEqual(data["sensitivity"]["threshold"], 27)
        self.assertTrue(data["sensitivity"]["is_default"])
        self.assertEqual(data["sensitivity"]["more_sensitive_threshold"], 18)
        self.assertEqual(data["sensitivity"]["less_sensitive_threshold"], 35)
        self.assertIn("当前灵敏度", data["sensitivity"]["summary"])
        self.assertIn("threshold=27", data["sensitivity"]["summary"])
        self.assertEqual(len(data["scene_list"]), 3)
        for path in data["scene_list"]:
            self.assertTrue(Path(path).is_file())
            self.assertGreater(Path(path).stat().st_size, 0)
        self.assertEqual(len(data["scenes"]), 3)
        self.assertAlmostEqual(data["scenes"][0]["start_time"], 0.0)
        self.assertAlmostEqual(data["scenes"][0]["duration"], 3.0, places=2)
        self.assertTrue(Path(data["scenes_json"]).is_file())
        self.assertTrue(Path(data["summary_json"]).is_file())
        scenes_doc = json.loads(
            Path(data["scenes_json"]).read_text(encoding="utf-8")
        )
        self.assertEqual(scenes_doc["sensitivity"]["threshold"], 27)

    def test_outputs_match_reference_command(self):
        """核心验证：除额外的 list-scenes 外，产物与参考命令逐字节一致。"""
        reference_dir = self.base / "out_reference"
        reference_dir.mkdir()
        scenedetect = scene_split.find_scenedetect()
        self.assertTrue(scenedetect)
        reference_command = list(scenedetect) + [
            "-i", str(self.video),
            "detect-content", "--threshold", "27", "--min-scene-len", "2",
            "split-video", "-o", str(reference_dir), "-q",
        ]
        reference = subprocess.run(
            reference_command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        self.assertEqual(
            reference.returncode,
            0,
            msg=f"{reference.stdout}\n{reference.stderr}",
        )

        output = self.base / "out_ours"
        completed = run_script(
            str(self.video), "--output", str(output), "--json"
        )
        self.assertEqual(
            completed.returncode,
            0,
            msg=f"{completed.stdout}\n{completed.stderr}",
        )

        reference_files = sorted(reference_dir.glob("*-Scene-*.mp4"))
        our_files = sorted(output.glob("*-Scene-*.mp4"))
        self.assertEqual(len(reference_files), len(our_files))
        self.assertGreater(len(our_files), 0)
        for reference_file, our_file in zip(reference_files, our_files):
            self.assertEqual(reference_file.name, our_file.name)
            self.assertEqual(
                sha256(reference_file),
                sha256(our_file),
                msg=f"{reference_file.name} 与参考命令输出不一致",
            )

    def test_human_report_shows_sensitivity_and_adjustment_hint(self):
        output = self.base / "out_human"
        completed = run_script(str(self.video), "--output", str(output))
        self.assertEqual(
            completed.returncode,
            0,
            msg=f"{completed.stdout}\n{completed.stderr}",
        )
        self.assertIn("当前灵敏度", completed.stdout)
        self.assertIn("threshold=27", completed.stdout)
        self.assertIn("默认值", completed.stdout)
        self.assertIn("切点太少", completed.stdout)
        self.assertIn("切点太碎", completed.stdout)
        self.assertIn("--threshold 18", completed.stdout)
        self.assertIn("--threshold 35", completed.stdout)

    def test_high_threshold_returns_one_scene(self):
        output = self.base / "out_high"
        completed = run_script(
            str(self.video),
            "--threshold", "254",
            "--output", str(output),
            "--json",
        )
        self.assertEqual(
            completed.returncode,
            0,
            msg=f"{completed.stdout}\n{completed.stderr}",
        )
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["data"]["scene_count"], 1)
        self.assertTrue(payload["data"]["warnings"])
        sensitivity = payload["data"]["sensitivity"]
        self.assertEqual(sensitivity["threshold"], 254)
        self.assertFalse(sensitivity["is_default"])
        self.assertIsNone(sensitivity["less_sensitive_threshold"])

    def test_single_scene_video(self):
        video = self.base / "single.mp4"
        make_color_video(video, ["orange"], seconds=5)
        output = self.base / "out_single"
        completed = run_script(
            str(video), "--output", str(output), "--json"
        )
        self.assertEqual(
            completed.returncode,
            0,
            msg=f"{completed.stdout}\n{completed.stderr}",
        )
        payload = json.loads(completed.stdout)
        self.assertEqual(payload["data"]["scene_count"], 1)
        self.assertTrue(Path(payload["data"]["scene_list"][0]).is_file())

    def test_repeated_run_does_not_mix_stale_outputs(self):
        output = self.base / "out_repeat"
        first = run_script(
            str(self.video),
            "--threshold", "27",
            "--output", str(output),
            "--json",
        )
        second = run_script(
            str(self.video),
            "--threshold", "254",
            "--output", str(output),
            "--json",
        )
        self.assertEqual(first.returncode, 0)
        self.assertEqual(second.returncode, 0)
        payload = json.loads(second.stdout)
        self.assertEqual(payload["data"]["scene_count"], 1)
        # 上一次的 Scene-002/003 不应残留在输出目录
        self.assertEqual(
            len(list(output.glob("*-Scene-*.mp4"))),
            1,
        )

    @unittest.skipIf(os.name == "nt", "伪造的 scenedetect 脚本只在 POSIX 下可执行")
    def test_timeout_cleans_partial_outputs(self):
        fake = self.base / "fake_scenedetect"
        partial_name = f"{self.video.stem}-Scene-001.mp4"
        fake.write_text(
            "#!/usr/bin/env python3\n"
            "import sys, time\n"
            "from pathlib import Path\n"
            "args = sys.argv\n"
            "out = Path(args[args.index('-o') + 1])\n"
            "out.mkdir(parents=True, exist_ok=True)\n"
            f"(out / {partial_name!r}).write_bytes(b'partial')\n"
            "time.sleep(30)\n",
            encoding="utf-8",
        )
        fake.chmod(0o755)
        output = self.base / "out_timeout"
        env = os.environ.copy()
        env["SCENEDETECT_BIN"] = str(fake)
        completed = subprocess.run(
            [
                sys.executable, str(SCRIPT), str(self.video),
                "--output", str(output),
                "--timeout", "1",
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=60,
        )
        self.assertEqual(completed.returncode, 1)
        payload = json.loads(completed.stdout)
        self.assertEqual(
            payload["code"],
            scene_split.CODE_VIDEO_SCENE_SPLIT_TIMEOUT,
        )
        self.assertEqual(list(output.glob("*-Scene-*.mp4")), [])
        self.assertTrue((output / "summary.json").is_file())

    def test_invalid_threshold(self):
        completed = run_script(
            str(self.video),
            "--threshold", "0",
            "--output", str(self.base / "out_invalid"),
            "--json",
        )
        self.assertEqual(completed.returncode, 1)
        payload = json.loads(completed.stdout)
        self.assertEqual(
            payload["code"],
            scene_split.CODE_PARAM_VALIDATION_FAILED,
        )

    def test_missing_video(self):
        completed = run_script(
            str(self.base / "missing.mp4"), "--json"
        )
        self.assertEqual(completed.returncode, 1)
        payload = json.loads(completed.stdout)
        self.assertEqual(
            payload["code"],
            scene_split.CODE_PARAM_VALIDATION_FAILED,
        )

    def test_url_rejected(self):
        completed = run_script(
            "https://example.com/video.mp4", "--json"
        )
        self.assertEqual(completed.returncode, 1)
        payload = json.loads(completed.stdout)
        self.assertEqual(
            payload["code"],
            scene_split.CODE_PARAM_VALIDATION_FAILED,
        )


if __name__ == "__main__":
    unittest.main()
