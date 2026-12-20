"""Create demo channels and sample videos (optional, for a first look).

Usage:  python seed.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import models as m  # noqa: E402
from app.db import MEDIA_DIR, Base, SessionLocal, engine  # noqa: E402
from app.security import hash_password  # noqa: E402

DEMO = [
    ("stromx", "Stromx", "The official stromx channel.", "stromx123"),
    ("aarav", "Aarav Sharma", "Tech reviews and building things in public.", "aarav123"),
    ("meera", "Meera Iyer", "Travel, food and slow living.", "meera123"),
]

TITLES = [
    ("Welcome to stromx", "A quick tour of the platform: upload, watch, subscribe."),
    ("Building this app in one evening", "How stromx itself was put together, start to finish."),
    ("5 things I learned about video on the web", "Range requests, codecs and why your player stutters."),
    ("Slow morning in Kochi", "Filter coffee, rain and a walk by the backwaters."),
    ("My first 100 subscribers", "What actually worked, and what did not."),
]


def make_sample_video(path, colour):
    """Render a 4 second test clip with ffmpeg; return False if ffmpeg is missing."""
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={colour}:s=640x360:d=4",
                "-vf", "drawtext=text='stromx':fontsize=48:fontcolor=white:x=(w-text_w)/2:y=(h-text_h)/2",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", path,
            ],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return True
    except (FileNotFoundError, subprocess.CalledProcessError):
        return False


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(m.User).count():
            print("Database already has users — nothing seeded.")
            return
        users = []
        for username, display, bio, password in DEMO:
            u = m.User(
                username=username,
                display_name=display,
                bio=bio,
                password_hash=hash_password(password),
            )
            db.add(u)
            users.append(u)
        db.commit()

        colours = ["0x1f1b3a", "0x2a1f45", "0x123244", "0x3a1f2c", "0x1f2f3a"]
        made = 0
        for i, (title, desc) in enumerate(TITLES):
            owner = users[i % len(users)]
            name = f"seed{i}.mp4"
            path = os.path.join(MEDIA_DIR, name)
            if not make_sample_video(path, colours[i % len(colours)]):
                print("ffmpeg is not available — skipping sample videos.")
                break
            db.add(
                m.Video(
                    owner_id=owner.id,
                    title=title,
                    description=desc,
                    filename=name,
                    mime="video/mp4",
                    size=os.path.getsize(path),
                    views=(i + 1) * 37,
                )
            )
            made += 1
        db.commit()
        print(f"Seeded {len(users)} channels and {made} videos.")
        print("Log in with stromx / stromx123")
    finally:
        db.close()


if __name__ == "__main__":
    main()
