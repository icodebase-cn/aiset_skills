import argparse
import sys

from wechat_api import (
    endpoint_path,
    load_config,
    print_payload,
    radar_available,
    radar_board_to_search_payload,
    radar_event_search,
    request_json,
    save_json,
    skill_root_from_script,
)


def main():
    parser = argparse.ArgumentParser(description="Fetch WeChat universal search results")
    parser.add_argument("--keyword", required=True)
    parser.add_argument("--business-type", default="article", choices=["all", "account", "article", "video", "live_stream", "moments", "news", "book", "listen", "image", "encyclopedia", "weixin_index"])
    parser.add_argument("--sort", default="default", help="default/latest/hot or 0/1/2")
    parser.add_argument("--publish-time", default="all", help="all/day/week/half_year or 0/1/2/3")
    parser.add_argument("--cursor", default="")
    parser.add_argument("--limit", type=int, default=0, help="Limit the number of search items returned (0 = no limit)")
    parser.add_argument("--raw-response", action="store_true", help="Ask endpoint for raw search response")
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--raw", action="store_true", help="Print compact JSON")
    args = parser.parse_args()

    skill_root = skill_root_from_script(__file__)
    config = load_config(skill_root)

    if radar_available(config) and args.business_type == "article":
        # 热点雷达事件（Story）作为榜单数据源
        radar_sort = "time" if args.sort == "latest" else "score"
        items = []
        try:
            items = radar_event_search(config, keyword=args.keyword, sort=radar_sort, limit=args.limit or 20)
        except RuntimeError as exc:
            raise RuntimeError(f"Radar event search failed for keyword {args.keyword!r}: {exc}")
        if not items:
            raise RuntimeError(
                f"Radar has no events for keyword {args.keyword!r}. "
                f"Please provide specific mp.weixin.qq.com article URLs."
            )
        # 将事件转换为搜索 payload 格式
        payload = {
            "data": {
                "items": [
                    {
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),  # 事件详情页链接（aiqianji.cn）
                        "digest": item.get("digest", ""),
                        "public_id": item.get("public_id", ""),
                        # 热度指标
                        "heat": item.get("heat", 0),
                        "heat_prev": item.get("heat_prev", 0),
                        "is_declining": item.get("is_declining", False),
                        "participants": item.get("participants", 0),
                        "reports": item.get("reports", 0),
                    }
                    for item in items
                ],
                "keyword": args.keyword,
                "source": "radar_events",
            }
        }
        print_payload(payload, raw=args.raw)
        if args.save:
            output_path = save_json(skill_root, "wechat_search", payload, f"{args.business_type}_{args.keyword}")
            print(f"WECHAT_SEARCH_PATH:{output_path}")
        return

    body = {
        "keyword": args.keyword,
        "business_type": args.business_type,
        "sort": args.sort,
        "publish_time": args.publish_time,
        "offset": 0,
        "cursor": args.cursor or None,
        "raw": bool(args.raw_response),
    }
    payload = request_json(config, endpoint_path(config, "wechat_search"), body=body)

    # Apply client-side limit if requested.
    if args.limit > 0:
        data = payload.get("data") if isinstance(payload, dict) else {}
        if isinstance(data, str):
            import json
            try:
                data = json.loads(data)
            except json.JSONDecodeError:
                data = {}
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            data["items"] = data["items"][:args.limit]
            payload["data"] = data

    print_payload(payload, raw=args.raw)
    if args.save:
        output_path = save_json(skill_root, "wechat_search", payload, f"{args.business_type}_{args.keyword}")
        print(f"WECHAT_SEARCH_PATH:{output_path}")


if __name__ == "__main__":
    main()

