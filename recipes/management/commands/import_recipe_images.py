import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.core.files.base import ContentFile
from django.db.models import Q
from recipes.models import Recipe

API = "https://commons.wikimedia.org/w/api.php"
ALLOWED = ("CC0", "CC BY", "CC BY-SA", "Public domain", "Public Domain")

def api_json(params):
    url = API + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "HoanKitchenPersonalRecipeSite/1.0 (image attribution and license metadata)"})
    with urllib.request.urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))

class Command(BaseCommand):
    help = "Tìm và tải ảnh món ăn từ Wikimedia Commons, chỉ nhận ảnh có giấy phép mở và lưu thông tin ghi công."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=30, help="Số công thức tối đa mỗi lần (mặc định 30)")
        parser.add_argument("--apply", action="store_true", help="Thực sự tải và lưu ảnh; bỏ tùy chọn này chỉ xem trước")

    def handle(self, *args, **options):
        limit = max(1, min(options["limit"], 200))
        recipes = Recipe.objects.filter(Q(image_file__isnull=True) | Q(image_file=""), image="").order_by("pk")[:limit]
        if not recipes:
            self.stdout.write(self.style.SUCCESS("Không còn công thức thiếu ảnh tải lên."))
            return
        self.stdout.write(f"Đang kiểm tra tối đa {len(recipes)} công thức thiếu ảnh.")
        saved = skipped = 0
        for recipe in recipes:
            try:
                query = recipe.title + " Vietnamese food"
                data = api_json({
                    "action":"query", "format":"json", "generator":"search",
                    "gsrsearch":query, "gsrnamespace":6, "gsrlimit":8,
                    "prop":"imageinfo", "iiprop":"url|extmetadata", "iiurlwidth":1200
                })
                pages = (data.get("query") or {}).get("pages") or {}
                chosen = None
                for page in pages.values():
                    info = (page.get("imageinfo") or [{}])[0]
                    meta = info.get("extmetadata") or {}
                    license_name = re.sub("<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value", "")).strip()
                    license_upper = license_name.upper()
                    if "NC" in license_upper or "ND" in license_upper:
                        continue
                    if not any(x.lower() in license_name.lower() for x in ALLOWED):
                        continue
                    image_url = info.get("thumburl") or info.get("url")
                    if image_url and image_url.lower().split("?")[0].endswith((".jpg",".jpeg",".png",".webp")):
                        chosen = (page, info, license_name, meta)
                        break
                if not chosen:
                    skipped += 1
                    self.stdout.write(f"BO QUA: {recipe.title} — không tìm thấy ảnh phù hợp có giấy phép mở.")
                    continue
                page, info, license_name, meta = chosen
                artist = re.sub("<[^>]+>", "", (meta.get("Artist") or {}).get("value", "Không rõ tác giả")).strip()
                source = info.get("descriptionurl", "")
                image_url = info.get("thumburl") or info.get("url")
                self.stdout.write(f"{recipe.title} ← {page.get('title')} [{license_name}] — {artist}")
                if options["apply"]:
                    request = urllib.request.Request(image_url, headers={"User-Agent":"HoanKitchenPersonalRecipeSite/1.0"})
                    with urllib.request.urlopen(request, timeout=35) as response:
                        raw = response.read(8 * 1024 * 1024 + 1)
                    if len(raw) > 8 * 1024 * 1024:
                        raise ValueError("Ảnh vượt quá 8 MB")
                    ext = Path(urllib.parse.urlparse(image_url).path).suffix.lower()
                    if ext not in (".jpg",".jpeg",".png",".webp"):
                        ext = ".jpg"
                    filename = f"recipe-{recipe.pk}{ext}"
                    recipe.image_file.save(filename, ContentFile(raw), save=False)
                    recipe.media_credit = f"{artist} — Wikimedia Commons; {license_name}; {source}"[:255]
                    recipe.save(update_fields=["image_file","media_credit"])
                    saved += 1
                time.sleep(0.25)
            except Exception as exc:
                skipped += 1
                self.stderr.write(f"LỖI {recipe.title}: {exc}")
        if options["apply"]:
            self.stdout.write(self.style.SUCCESS(f"Hoàn tất: đã lưu {saved} ảnh; bỏ qua {skipped} món."))
        else:
            self.stdout.write(self.style.WARNING(f"Chế độ xem trước: tìm thấy {saved} ảnh có thể tải, bỏ qua {skipped}. Chạy lại với --apply để lưu ảnh."))
