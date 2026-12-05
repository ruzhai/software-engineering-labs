"""区分反复创建 Tk 应用的资源生命周期与业务逻辑；不创建或删除业务数据。"""

import argparse
import gc
from pathlib import Path

from hotel.context import build_services
from hotel.ui.app import App, nav_items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--loops", type=int, default=30)
    args = parser.parse_args()
    services = build_services(Path("data/hotel.db"))
    actors = [services.account.login(phone, "secret1") for phone in (
        "13800000001", "13900000003", "13900000002", "13900000001"
    )]
    for index in range(args.loops):
        if args.collect:
            gc.collect()
        window = App(services)
        try:
            window.update()
            for actor in actors:
                window.after_login(actor)
                for _, screen in nav_items(actor.role):
                    window.show(screen)
                    window.update()
        finally:
            window.destroy()
        del window
    print(f"PASS: {args.loops} App lifecycles, collect={args.collect}")


if __name__ == "__main__":
    main()
