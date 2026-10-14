import argparse
import sys

from wechat_api import (
    article_from_account_item,
    endpoint_path,
    load_config,
    print_payload,
    radar_available,
    radar_board_search,
    radar_push_board_items,
    request_json,
    save_json,
    skill_root_from_script,
)


def main():
    parser = argparse.ArgumentParser(description="Fetch one page or multiple pages of WeChat MP account articles")
    parser.add_argument("--username", required=True, help="Official account gh_username, e.g. gh_xxx")
    parser.add_argument("--page-size", type=int, default=20)
    parser.add_argument("--offset", default="")
    parser.add_argument("--item-show-type", type=int, default=0)
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--raw-response", action="store_true")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)

    if radar_available(config):
        items = []
        try:
            items = radar_board_search(config, account=args.username, sort="time", limit=max(args.pages, 1) * args.page_size)
        except RuntimeError as exc:
            print(f"[AccountArticles] Radar board account search failed ({exc}); falling back to account API", file=sys.stderr)
        if items:
            articles = [
                {
                    "title": it.get("title") or "",
                    "digest": it.get("digest") or "",
                    "url": it.get("url") or "",
                    "cover": it.get("cover") or "",
                    "create_time": it.get("publish_time") or "",
                    "update_time": it.get("updated_at") or "",
                    "app_msg_id": "",
                    "idx": "",
                    "msg_type": "",
                    "item_show_type": args.item_show_type,
                }
                for it in items
                if isinstance(it, dict)
            ]
            result = {"data": {"articles": articles, "account": args.username, "is_end": True, "radar_board": True}}
            print_payload(result, raw=args.raw)
            if args.save:
                output_path = save_json(skill_root, "account_articles", result, args.username)
                print(f"ACCOUNT_ARTICLES_PATH:{output_path}")
            return
        print(f"[AccountArticles] Radar board has no items for account {args.username!r}; falling back to account API", file=sys.stderr)

    pages = []
    offset = args.offset
    for _ in range(max(args.pages, 1)):
        body = {
            "username": args.username,
            "page_size": args.page_size,
            "offset": offset or "",
            "item_show_type": args.item_show_type,
            "raw": bool(args.raw_response),
        }
        payload = request_json(config, endpoint_path(config, "account_articles"), body=body)
        pages.append(payload)
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, str):
            import json

            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        if not isinstance(data, dict) or data.get("is_end") or not data.get("next_offset"):
            break
        offset = data.get("next_offset")

    result = pages[0] if len(pages) == 1 else {"pages": pages}
    print_payload(result, raw=args.raw)
    if radar_available(config) and isinstance(result, dict):
        # Radar mode: persist legacy account articles into the shared board (best-effort).
        data = result.get("data") if isinstance(result.get("data"), dict) else {}
        articles = data.get("articles") if isinstance(data.get("articles"), list) else []
        radar_push_board_items(
            config,
            [article_from_account_item(item, args.username) for item in articles if isinstance(item, dict)],
            keyword="",
        )
    if args.save:
        output_path = save_json(skill_root, "account_articles", result, args.username)
        print(f"ACCOUNT_ARTICLES_PATH:{output_path}")


if __name__ == "__main__":
    main()

