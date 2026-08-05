import argparse

from wechat_api import endpoint_path, load_config, print_payload, request_json, save_json, skill_root_from_script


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
    if args.save:
        output_path = save_json(skill_root, "account_articles", result, args.username)
        print(f"ACCOUNT_ARTICLES_PATH:{output_path}")


if __name__ == "__main__":
    main()

