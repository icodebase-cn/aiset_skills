import argparse

from wechat_api import endpoint_path, load_config, print_payload, request_json, save_json, skill_root_from_script


def main():
    parser = argparse.ArgumentParser(description="Fetch WeChat MP article comments")
    parser.add_argument("--url", required=True)
    parser.add_argument("--buffer", default="")
    parser.add_argument("--pages", type=int, default=1)
    parser.add_argument("--raw-response", action="store_true")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)
    pages = []
    buffer = args.buffer
    for _ in range(max(args.pages, 1)):
        payload = request_json(
            config,
            endpoint_path(config, "article_comments"),
            body={"url": args.url, "buffer": buffer or "", "raw": bool(args.raw_response)},
        )
        pages.append(payload)
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, str):
            import json

            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        if not isinstance(data, dict) or not data.get("has_more") or not data.get("buffer"):
            break
        buffer = data.get("buffer")

    result = pages[0] if len(pages) == 1 else {"pages": pages}
    print_payload(result, raw=args.raw)
    if args.save:
        output_path = save_json(skill_root, "article_comments", result, "article")
        print(f"ARTICLE_COMMENTS_PATH:{output_path}")


if __name__ == "__main__":
    main()

