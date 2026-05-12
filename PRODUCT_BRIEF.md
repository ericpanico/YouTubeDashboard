# YouTube Intelligence Dashboard Product Brief

Build a local web application that monitors a configurable list of YouTube channels.

Core goals:
- Track channel stats such as subscribers, total views, and video count.
- Track video metadata such as title, URL, publish date, duration, views, likes, comments, and whether it appears to be a Short or long-form video.
- Store data locally in SQLite.
- Pull transcripts/captions where available.
- Run recurring collection jobs every few hours.
- Detect unusually fast-performing videos.
- Send an iPhone push notification when an outlier is detected.
- Provide a local web dashboard where I can browse channels, filter by date range, sort videos, and read transcripts.

Important:
- Do not blindly follow any proposed implementation I give you.
- Treat this as a product goal and choose the best practical architecture.
- Favor a reliable MVP over a giant fragile build.
- Use secure configuration practices. Do not hard-code API keys.
- Make it easy to run locally on Linux.
- Explain tradeoffs before writing code.