"""Read-only BISTU JWXT CLI. Credentials are read from the process environment."""

import argparse
import base64
import binascii
from datetime import date
import json
import os
import re
import secrets
import sys
from unittest.mock import patch
from urllib.parse import unquote_plus, urlsplit


SSO = "https://sso.bistu.edu.cn"
JWXT = "https://jwxt.bistu.edu.cn"
HOME_API = "/jwapp/sys/homeapp/api/home/"
CAS = "/jwapp/sys/yjsrzfwapp/bistuLogin/casLogin.do"
ROOM_MODULE = "/jwapp/sys/jsjy"
ROOM_API = ROOM_MODULE + "/modules/jsjysq/"
AJAX = {"X-Requested-With": "XMLHttpRequest"}


class QueryError(Exception):
    pass


def encrypt_password(public_key, password):
    from gmssl import sm2

    point = base64.b64decode(public_key, validate=True)
    if len(point) != 65 or point[0] != 4:
        raise QueryError("BISTU SSO returned an invalid SM2 public key.")
    cipher = sm2.CryptSM2(private_key="", public_key=point.hex(), mode=1)
    # gmssl strips leading 0/4 digits beyond the point prefix and defaults to random.choice.
    cipher.public_key = point[1:].hex()
    order = int(cipher.ecc_table["n"], 16)
    with patch.object(sm2.func, "random_hex",
                      lambda width: format(secrets.randbelow(order - 1) + 1, f"0{width}x")):
        encrypted = cipher.encrypt(password.encode("utf-8"))
    if encrypted is None:
        raise QueryError("SM2 encryption failed.")
    return base64.b64encode(b"\x04" + encrypted).decode("ascii")


def login(session, username, password):
    session.get(SSO + "/login", params={"service": SSO + "/"},
                allow_redirects=False, timeout=20).raise_for_status()
    rules = session.get(SSO + "/api/reset/rules", timeout=20)
    rules.raise_for_status()
    cookie = session.cookies.get("COOKIE_INFO")
    if cookie is None:
        raise QueryError("BISTU SSO did not return a login flow.")
    flow_key = json.loads(unquote_plus(cookie))["data"]["flowKey"]
    encrypted = encrypt_password(rules.json()["data"]["encrypt"]["publicKey"], password)
    response = session.post(SSO + "/username-password/login", json={
        "flowKey": flow_key, "username": username, "password": encrypted,
    }, allow_redirects=False, timeout=20)
    response.raise_for_status()
    result = response.json()
    if str(result.get("code")) != "666666" or not (result.get("data") or {}).get("tgc"):
        raise QueryError("BISTU authentication failed. Check credentials before retrying.")
    response = session.get(JWXT + CAS, timeout=20)
    response.raise_for_status()
    if urlsplit(response.url).hostname != "jwxt.bistu.edu.cn":
        raise QueryError("BISTU did not establish a JWXT session.")


def jwxt_data(session, path, *, form=None, params=None, ajax=False):
    response = session.request("GET" if form is None else "POST", JWXT + path,
                               params=params, data=form, headers=AJAX if ajax else None,
                               timeout=20)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or str(payload.get("code")) != "0":
        raise QueryError("JWXT rejected the query.")
    return payload["datas"]


def rows(value):
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        raise QueryError("JWXT returned an invalid list.")
    return value


def schedule_data(data):
    groups = {}
    weekdays = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    for name, key in (("arranged", "arrangedList"), ("merged", "mergeArrangedList"),
                      ("unarranged", "notArrangeList"), ("practice", "practiceList")):
        courses = []
        for course in rows(data.get(key, [])):
            pattern = course.get("week")
            day = int(course.get("dayOfWeek") or 0)
            courses.append({
                **course,
                "dayOfWeek": weekdays[day - 1] if 1 <= day <= 7 else None,
                "weekPattern": pattern,
                "weeks": [index for index, bit in enumerate(pattern or "", 1) if bit == "1"],
            })
        groups[name] = courses
    groups["allCourses"] = [course for courses in groups.values() for course in courses]
    return groups


def open_room_module(session):
    response = session.get(JWXT + ROOM_MODULE + "/*default/index.do",
                           params={"THEME": "indigo", "EMAP_LANG": "zh", "forceApp": "jsjy"},
                           timeout=20)
    response.raise_for_status()


def empty_rooms(session, args, *, for_borrowing=False):
    day = args.date.isoformat()
    first, last = str(args.first_section), str(args.last_section)

    def condition(name, caption, builder_list, builder, value, display=None):
        result = dict(name=name, caption=caption, builderList=builder_list,
                      builder=builder, value=value, linkOpt="AND")
        if display is not None:
            result["value_display"] = display
        return result

    campus_name = {"10": "沙河校区", "20": "小营校区"}.get(args.campus)
    conditions = [
        condition("XXXQDM", "校区", "cbl_List", "equal", args.campus, campus_name),
        condition("KSJC", "开始节次", "cbl_List", "equal", first, f"第{first}节"),
        condition("JSJC", "结束节次", "cbl_List", "equal", last, f"第{last}节"),
        condition("KSRQ", "开始日期", "cbl_String", "include", day),
        condition("JSRQ", "结束日期", "cbl_String", "include", day),
        condition("SKZWS", "上课座位数", "cbl_Other", "moreEqual", args.min_seats),
        {"name": "DZLYLX", "value": "JSJY"},
    ]
    open_room_module(session)
    selection = borrowing_selection(session, day, first, last, args.min_seats) if for_borrowing else None
    page = jwxt_data(session, ROOM_API + "cxkxjs.do", ajax=True, form={
        "querySetting": json.dumps(conditions, ensure_ascii=False),
        "KSRQ": day, "JSRQ": day, "KSJC": first, "JSJC": last,
        "*order": "+LC,+SKZWS,+WID", "pageSize": 30, "pageNumber": args.page,
    })["cxkxjs"]
    total = int(page["totalSize"])
    number = int(page.get("pageNumber") or args.page)
    size = int(page.get("pageSize") or 30)
    room_rows = rows(page.get("rows", [] if total == 0 else None))
    if total < 0 or number != args.page or size < 1 or len(room_rows) > size:
        raise QueryError("JWXT returned invalid classroom pagination.")
    if selection is not None:
        room_rows = [{**room, **selection} for room in room_rows]
    return dict(rows=room_rows, totalSize=total, pageNumber=number, pageSize=size)


def borrowing_selection(session, day, first, last, people):
    blocked = jwxt_data(session, ROOM_API + "pdbkjysjsz.do",
                        form={"KSSJ": day, "JSSJ": day}, ajax=True)["pdbkjysjsz"]
    if rows(blocked["rows"]):
        raise QueryError("The requested date is outside the allowed borrowing period.")

    calendar = jwxt_data(session, ROOM_API + "jcrqszxnxq.do",
                         form={"KSRQ": day, "JSRQ": day}, ajax=True)["jcrqszxnxq"]
    if str(calendar["extParams"].get("code")) != "1":
        raise QueryError("JWXT did not accept this date for classroom borrowing.")
    terms = rows(calendar["rows"])
    if not terms or not terms[0].get("DM"):
        raise QueryError("JWXT did not identify the borrowing date's term.")

    return {
        "XNXQDM": terms[0]["DM"], "XNXQDM_DISPLAY": terms[0].get("XQ"),
        "KSRQ": day, "JSRQ": day, "KSJC": first, "JSJC": last,
        "SYSJ": f"第{first}节-第{last}节", "SYRQ": f"{day}-{day}",
        "KSSJ": None, "JSSJ": None, "currentSearch": 0, "JSJYRS": people,
    }


def borrowing_history(session, username, term, page_number):
    open_room_module(session)
    conditions = [{"name": "SQR", "builder": "equal", "linkOpt": "AND", "value": username}]
    if term:
        conditions.append({"name": "XNXQDM", "builder": "equal", "linkOpt": "AND", "value": term})
    page = jwxt_data(session, ROOM_API + "cxjsjydj.do", ajax=True, form={
        "querySetting": json.dumps(conditions),
        "*order": "-SQRQ", "pageNumber": page_number, "pageSize": 30,
    })["cxjsjydj"]
    history = rows(page["rows"])
    if any(str(record.get("SQR")) != username for record in history):
        raise QueryError("JWXT did not restrict borrowing records to the signed-in applicant.")
    fields = ("JYBH", "XNXQDM", "JASMC", "SYRQ", "SYSJ", "SQRQ", "SHZT", "SHZT_DISPLAY", "JYYTMS")
    return {
        "rows": [{field: record.get(field) for field in fields} for record in history],
        "totalSize": int(page["totalSize"]),
        "pageNumber": int(page.get("pageNumber") or page_number),
        "pageSize": int(page.get("pageSize") or 30),
    }


def query(session, args):
    match args.command:
        case "terms":
            return rows(jwxt_data(session, HOME_API + "kb/xnxq.do"))
        case "campuses":
            return rows(jwxt_data(session, HOME_API + "student/getMyScheduledCampus.do",
                                  params={"termCode": args.term}))
        case "weeks":
            data = jwxt_data(session, "/jwapp/sys/kbbpapp/api/schoolCalendar/getTermWeeks.do",
                             form={"XNXQDM": args.term})
            return [{**week, "startDate": date.fromisoformat(week["startDate"][:10]).isoformat(),
                     "endDate": date.fromisoformat(week["endDate"][:10]).isoformat()}
                    for week in rows(data["getTermWeeks"])]
        case "grades":
            term = args.term
            if term is None:
                terms = rows(jwxt_data(session, HOME_API + "kb/xnxq.do"))
                term = next((row["itemCode"] for row in terms if row.get("selected") is True), None)
                if term is None:
                    raise QueryError("JWXT did not mark a current term. Specify TERM.")
            return rows(jwxt_data(session, HOME_API + "student/scores.do",
                                  params={"termCode": term}))
        case "schedule":
            form = {"XNXQDM": args.term, "XQDM": args.campus}
            if args.week is not None:
                form["ZC"] = args.week
            data = jwxt_data(session, "/jwapp/sys/kbapp/api/wdkbcx/getMyScheduleDetail.do", form=form)
            return schedule_data(data["getMyScheduleDetail"])
        case "exams":
            data = jwxt_data(session, "/jwapp/sys/wdkwapp/api/wdks/queryMyExamArrangeMent.do",
                             form={"XNXQDM": args.term}, ajax=True)["queryMyExamArrangeMent"]
            return {key: rows(data[key]) for key in ("arranged", "notArranged")}
        case "announcements":
            data = jwxt_data(session, HOME_API + "announcement.do", params={"userType": "student"})
            rows(data["announcements"])
            return data
        case "gpa":
            return required_gpa(session)
        case "rooms" | "borrow-rooms":
            return empty_rooms(session, args, for_borrowing=args.command == "borrow-rooms")
        case "borrow-history":
            return borrowing_history(session, os.environ["BISTU_USERNAME"], args.term, args.page)


def required_gpa(session):
    report = "/jwapp/sys/xyjctjapp/*default/index.do"
    session.get(JWXT + report, params={"forceApp": "xyjctjapp"}, timeout=20).raise_for_status()
    data = jwxt_data(session, "/jwapp/sys/byshapp/api/grbg/queryXsjbxx.do", form={}, ajax=True)
    message = data["queryXsjbxx"].get("xsgpaBistuMsg")
    if not isinstance(message, str):
        raise QueryError("The academic progress report did not provide GPA values.")

    result = {}
    for item in message.split("|"):
        label, _, value = item.replace("：", ":", 1).partition(":")
        field = {"必修课平均学分绩点": "requiredCourseGpa", "加权平均分": "weightedAverageScore"}.get(label.strip())
        if field and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value.strip()):
            result[field] = value.strip()
    if not result:
        raise QueryError("The academic progress report did not provide GPA values.")
    return result


def positive(text):
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def iso_date(text):
    day = date.fromisoformat(text)
    if day.isoformat() != text:
        raise argparse.ArgumentTypeError("use YYYY-MM-DD")
    return day


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("terms", "campuses", "weeks", "grades", "schedule", "exams", "announcements",
                    "rooms", "borrow-rooms", "borrow-history", "gpa"):
        sub = commands.add_parser(command)
        if command in ("campuses", "weeks", "schedule", "exams"):
            sub.add_argument("term", metavar="TERM")
        if command == "grades":
            sub.add_argument("term", metavar="TERM", nargs="?")
        if command == "borrow-history":
            sub.add_argument("--term", metavar="TERM")
            sub.add_argument("--page", metavar="PAGE", type=positive, default=1)
        if command in ("schedule", "rooms", "borrow-rooms"):
            sub.add_argument("campus", metavar="CAMPUS")
        if command == "schedule":
            sub.add_argument("week", metavar="WEEK", type=positive, nargs="?")
        if command in ("rooms", "borrow-rooms"):
            sub.add_argument("date", metavar="DATE", type=iso_date)
            sub.add_argument("first_section", metavar="FIRST_SECTION", type=positive)
            sub.add_argument("last_section", metavar="LAST_SECTION", type=positive)
            if command == "rooms":
                sub.add_argument("min_seats", metavar="MIN_SEATS", type=positive, nargs="?", default=1)
            else:
                sub.add_argument("min_seats", metavar="PEOPLE", type=positive)
            sub.add_argument("page", metavar="PAGE", type=positive, nargs="?", default=1)
    args = parser.parse_args()
    if args.command in ("rooms", "borrow-rooms") and not 1 <= args.first_section <= args.last_section <= 24:
        parser.error("sections must be in ascending order and within 1–24")
    return args


def main():
    args = parse_args()
    username = os.environ.get("BISTU_USERNAME", "")
    password = os.environ.get("BISTU_PASSWORD")
    if not username.strip() or not password:
        print("Missing BISTU_USERNAME or BISTU_PASSWORD.", file=sys.stderr)
        return 2
    try:
        import truststore
        truststore.inject_into_ssl()
        import requests
        from gmssl import sm2  # Check dependencies before contacting SSO.
    except ImportError:
        print("Install dependencies from scripts/requirements.txt.", file=sys.stderr)
        return 2
    try:
        with requests.Session() as session:
            login(session, username, password)
            result = query(session, args)
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
    except QueryError as error:
        print(error, file=sys.stderr)
        return 1
    except requests.RequestException:
        print("JWXT or BISTU SSO request failed.", file=sys.stderr)
        return 1
    except (AttributeError, KeyError, TypeError, ValueError, binascii.Error):
        print("BISTU returned an unexpected response.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
