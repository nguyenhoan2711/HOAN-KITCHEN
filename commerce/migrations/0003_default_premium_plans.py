from django.db import migrations


def create_plans(apps,schema_editor):
    Plan=apps.get_model('commerce','PremiumPlan')
    configs=[
        ('personal','Cá nhân',79000,1,'Lập thực đơn, ước tính chi phí bữa ăn và trải nghiệm không banner quảng cáo.'),
        ('family','Gia đình',149000,5,'Tối đa năm tài khoản gia đình sau khi được mời và xác nhận. Quản lý bữa ăn và dự kiến chi phí.'),
        ('student','Sinh viên',49000,1,'Gói tiết kiệm cho sinh viên, sử dụng công cụ kế hoạch ăn uống và ngân sách.'),
    ]
    for audience,name,price,seats,description in configs:
        if not Plan.objects.filter(audience=audience).exists():
            Plan.objects.create(name=name,audience=audience,monthly_price=price,seats=seats,
                description=description,active=True)

class Migration(migrations.Migration):
    dependencies=[('commerce','0002_premiumplan_audience_premiumplan_seats_and_more')]
    operations=[migrations.RunPython(create_plans,migrations.RunPython.noop)]
