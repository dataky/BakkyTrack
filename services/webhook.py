from i18n import number, tr
import urllib.request
import urllib.error
import json
import threading

class DiscordWebhookService:
    def __init__(self, config, signals):
        self.config = config
        self.signals = signals

    def send_match_result(self, result, my_score, opp_score, mmr_change):
        url = self.config.get("webhook_url", "").strip()
        if not self.config.get("webhook_enabled", False) or not url:
            return
            
        def _send():
            try:
                color = 0x00e676 if result == "win" else 0xff3d57
                title = tr("Victory") if result == "win" else tr("Defeat")
                sign = "+" if mmr_change is not None and mmr_change > 0 else ""
                mmr_text = f"{sign}{number(mmr_change)}" if mmr_change is not None else tr("Unavailable")
                my_score_text = number(my_score) if my_score is not None else "—"
                opp_score_text = number(opp_score) if opp_score is not None else "—"
                
                payload = {
                    "username": "BakkyTrack",
                    "embeds": [{
                        "title": tr("Match ended: {result}", result=title),
                        "color": color,
                        "fields": [
                            {"name": tr("Score"), "value": f"{my_score_text} - {opp_score_text}", "inline": True},
                            {"name": "MMR", "value": mmr_text, "inline": True}
                        ]
                    }]
                }
                
                req = urllib.request.Request(
                    url, 
                    data=json.dumps(payload).encode('utf-8'),
                    headers={'User-Agent': 'BakkyTrack', 'Content-Type': 'application/json'}
                )
                
                with urllib.request.urlopen(req, timeout=5) as response:
                    pass
                self.signals.log_event.emit(tr('[Webhook] Match result sent.'))
            except Exception as e:
                self.signals.log_event.emit(tr('[Webhook] Could not send the result: {error}', error=e))
                
        threading.Thread(target=_send, daemon=True).start()
