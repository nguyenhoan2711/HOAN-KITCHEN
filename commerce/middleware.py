from .services import register_visit

class VisitTrackingMiddleware:
    """Đếm 1 lượt/ngày/người cho trang công khai HTML, không đếm request AJAX/static."""
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        response=self.get_response(request)
        path=request.path
        if (request.method=='GET' and response.status_code==200 and
                response.get('Content-Type','').startswith('text/html') and
                not request.headers.get('X-Partial-Navigation') and
                not path.startswith(('/quan-tri/','/django-admin/','/static/','/media/'))):
            try:register_visit(request)
            except Exception:pass  # Không ngăn người dùng xem trang nếu bảng tracking chưa migrate.
        return response
