from datetime import datetime
from zoneinfo import ZoneInfo


def get_current_datetime_context():

    now = datetime.now(ZoneInfo("Asia/Kolkata"))

    return f"""
CURRENT DATE AND TIME CONTEXT:

- Current date: {now.strftime("%A, %B %d, %Y")}
- Current time: {now.strftime("%I:%M:%S %p")}
- Timezone: Asia/Kolkata (IST, UTC+05:30)

IMPORTANT:
- Treat this date and time as authoritative.
- Never guess the current date using your training data.
- Use this context when answering questions about today,
  yesterday, tomorrow, or the current time.
"""