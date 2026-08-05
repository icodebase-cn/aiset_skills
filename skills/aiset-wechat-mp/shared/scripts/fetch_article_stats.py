import argparse

from wechat_api import endpoint_path, load_config, print_payload, request_json, save_json, skill_root_from_script


def main():
    parser = argparse.ArgumentParser(description="Fetch WeChat MP article stats")
    parser.add_argument("--url", required=True)
    parser.add_argument("--raw-response", action="store_true")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)
    payload = request_json(config, endpoint_path(config, "article_stats"), body={"url": args.url, "raw": bool(args.raw_response)})
    print_payload(payload, raw=args.raw)
    if args.save:
        output_path = save_json(skill_root, "article_stats", payload, "article")
        print(f"ARTICLE_STATS_PATH:{output_path}")


if __name__ == "__main__":
    main()

