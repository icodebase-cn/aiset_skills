import argparse

from wechat_api import endpoint_path, load_config, print_payload, request_json, save_json, skill_root_from_script


def main():
    parser = argparse.ArgumentParser(description="Fetch WeChat MP comment replies")
    parser.add_argument("--url", required=True)
    parser.add_argument("--content-id", default="")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--all-pages", action="store_true")
    parser.add_argument("--raw-response", action="store_true")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)
    body = {
        "url": args.url,
        "content_id": args.content_id or "",
        "offset": args.offset,
        "all_pages": bool(args.all_pages),
        "raw": bool(args.raw_response),
    }
    payload = request_json(config, endpoint_path(config, "comment_replies"), body=body)
    print_payload(payload, raw=args.raw)
    if args.save:
        output_path = save_json(skill_root, "comment_replies", payload, args.content_id or "auto")
        print(f"COMMENT_REPLIES_PATH:{output_path}")


if __name__ == "__main__":
    main()

