import os
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

BOT_TOKEN = os.environ["TG_BOT_TOKEN"]
GH_TOKEN = os.environ["GH_TOKEN"]
GH_REPO = os.environ["GH_REPO"]  # owner/repo
ADMIN_ID = int(os.environ["ADMIN_ID"])  # رقم حسابك في تليجرام

def trigger_workflow(mode: str) -> str:
    url = f"https://api.github.com/repos/{GH_REPO}/actions/workflows/daily_episode.yml/dispatches"
    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {GH_TOKEN}", "Accept": "application/vnd.github+json"},
        json={"ref": "main", "inputs": {"mode": mode}},
        timeout=20,
    )
    return "تم إرسال أمر التشغيل بنجاح" if r.status_code == 204 else f"فشل: {r.status_code} {r.text}"

async def run_gen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(trigger_workflow("preview"))

async def run_publish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(trigger_workflow("full"))

def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("gen", run_gen))
    app.add_handler(CommandHandler("publish", run_publish))
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
