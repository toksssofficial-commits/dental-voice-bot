import os
import json
from flask import Flask, request, jsonify
import gspread

app = Flask(__name__)

# სერვერზე კითხულობს Environment Variable-დან, ლოკალურად კი credentials.json-დან
creds_env = os.environ.get("GOOGLE_CREDENTIALS")
if creds_env:
    gc = gspread.service_account_from_dict(json.loads(creds_env))
else:
    gc = gspread.service_account(filename="credentials.json")

# ცხრილის ერთჯერადი ქეშირება მაქსიმალური სისწრაფისთვის
SHEET = gc.open("Dental_Clinic").sheet1


def detect_columns(headers):
    h_lower = [h.strip().lower() for h in headers]
    date_idx, time_idx, status_idx, name_idx = 0, 1, 2, 3
    for i, h in enumerate(h_lower):
        if any(k in h for k in ["date", "თარიღ"]):
            date_idx = i
        elif any(k in h for k in ["time", "დრო", "საათ"]):
            time_idx = i
        elif any(k in h for k in ["status", "სტატუს"]):
            status_idx = i
        elif any(k in h for k in ["patient", "name", "სახელ", "პაციენტ"]):
            name_idx = i
    return date_idx, time_idx, status_idx, name_idx


def check_availability():
    try:
        rows = SHEET.get_all_values()
        if len(rows) <= 1:
            return "ცხრილში თავისუფალი საათები ჯერ არ არის დამატებული."

        d_i, t_i, s_i, _ = detect_columns(rows[0])
        free_slots = []
        for row in rows[1:]:
            if len(row) <= max(d_i, t_i):
                continue
            status = row[s_i].strip().lower() if len(row) > s_i else ""
            if status not in ["booked", "დაჯავშნილი", "დაკავებული"]:
                date_val = row[d_i].strip()
                time_val = row[t_i].strip()
                if date_val or time_val:
                    free_slots.append(f"{date_val} - {time_val}")

        if not free_slots:
            return "ამ ეტაპზე ყველა საათი დაკავებულია."
        return "თავისუფალი საათებია: " + ", ".join(free_slots[:10])
    except Exception as e:
        return f"შეცდომა გრაფიკის შემოწმებისას: {str(e)}"


def book_appointment(date_str="", time_str="", patient_name="პაციენტი"):
    try:
        rows = SHEET.get_all_values()
        if len(rows) <= 1:
            return "გრაფიკი ცარიელია."

        d_i, t_i, s_i, n_i = detect_columns(rows[0])
        clean_hour = time_str.strip().split(":")[0] if ":" in time_str else time_str.strip()

        for row_num, row in enumerate(rows[1:], start=2):
            row_date = row[d_i].strip() if len(row) > d_i else ""
            row_time = row[t_i].strip() if len(row) > t_i else ""
            row_status = row[s_i].strip().lower() if len(row) > s_i else ""

            if row_status in ["booked", "დაჯავშნილი", "დაკავებული"]:
                continue

            date_match = (not date_str) or (date_str.strip() in row_date) or (row_date in date_str.strip())
            time_match = (not clean_hour) or (clean_hour in row_time)

            if date_match and time_match:
                SHEET.update_cell(row_num, s_i + 1, "Booked")
                SHEET.update_cell(row_num, n_i + 1, patient_name.strip())
                return f"ვიზიტი წარმატებით დაიჯავშნა: {row_date}, {row_time}-ზე, პაციენტი: {patient_name}."

        return "მითითებული დრო თავისუფალი არ აღმოჩნდა. სცადეთ სხვა საათი."
    except Exception as e:
        return f"შეცდომა დაჯავშნისას: {str(e)}"


@app.route("/", methods=["GET"])
def home():
    return "Vapi Dental Server მუშაობს!"


@app.route("/vapi/webhook", methods=["POST"])
def vapi_webhook():
    data = request.get_json(silent=True) or {}
    message = data.get("message", {})
    msg_type = message.get("type")

    if msg_type == "tool-calls":
        results = []
        for tool_call in message.get("toolCalls", []):
            call_id = tool_call.get("id")
            func = tool_call.get("function", {})
            fn_name = func.get("name")
            args = func.get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args) if args else {}

            if fn_name == "check_availability":
                output = check_availability()
            elif fn_name == "book_appointment":
                output = book_appointment(
                    date_str=args.get("date", ""),
                    time_str=args.get("time", ""),
                    patient_name=args.get("patient_name", "პაციენტი"),
                )
            else:
                output = "უცნობი ფუნქცია."

            results.append({"toolCallId": call_id, "result": output})
        return jsonify({"results": results})

    return jsonify({"status": "ok"})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    app.run(host="0.0.0.0", port=port)