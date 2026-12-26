from decimal import Decimal
from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.contrib.sessions.middleware import SessionMiddleware
from recipes.models import Category, Ingredient, Recipe, RecipeIngredient
from planner.models import MealPlan
from .models import (Supplier, Product, Banner, PartnerClick, PartnerConversion, Order, FinanceEntry,
                     PremiumPlan, PremiumSubscription, WheelPrize, WheelSpin, VisitorDay, NutritionFact)
from .services import (active_premium, confirm_order, confirm_premium, finance_summary,
                       recipe_nutrition, spin_once)

class CommerceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin=User.objects.create_superuser('admin_commerce','admin@example.test','StrongAdminTest987!')
        cls.member=User.objects.create_user('buyer_commerce','buyer@example.test','StrongBuyerTest987!')
        cls.staff=User.objects.create_user('editor_commerce','editor@example.test','StrongStaffTest987!',is_staff=True)
        cls.supplier=Supplier.objects.create(name='Nhà cung cấp thử nghiệm')
        cls.ingredient=Ingredient.objects.create(name='Thịt bò')
        cls.product=Product.objects.create(name='Thịt bò 500g thử nghiệm',category='ingredient',supplier=cls.supplier,ingredient=cls.ingredient,price=Decimal('95000'),quantity_available=10,unit='500g',affiliate_url='https://example.org/p/item',is_published=True)
        cls.category=Category.objects.create(name='Món thử nghiệm kinh doanh',slug='mon-thu-kinh-doanh')
        cls.recipe=Recipe.objects.create(title='Bò xào thử nghiệm',slug='bo-xao-thu-nghiem',summary='Món thử',category=cls.category,budget=45000,servings=2)
        cls.ri=RecipeIngredient.objects.create(recipe=cls.recipe,ingredient=cls.ingredient,amount=100,unit='g')

    def test_shop_public_and_product_detail(self):
        self.assertContains(self.client.get(reverse('shop')),'Thịt bò 500g')
        self.assertContains(self.client.get(reverse('shop_detail',args=[self.product.pk])),'Nhà cung cấp thử nghiệm')

    def test_cart_without_payment(self):
        self.client.force_login(self.member)
        self.client.post(reverse('shop_cart_add',args=[self.product.pk]),{'quantity':2})
        self.assertContains(self.client.get(reverse('shop_cart')),'190.000')
        r=self.client.post(reverse('shop_checkout'),{'recipient_name':'Minh','phone':'0901234567','address':'Hà Nội','note':''})
        self.assertEqual(r.status_code,302)
        order=Order.objects.get(user=self.member)
        self.assertEqual(order.status,'pending')
        self.assertEqual(order.total_amount,Decimal('190000'))
        self.product.refresh_from_db();self.assertEqual(self.product.quantity_available,10)
        self.assertFalse(FinanceEntry.objects.exists())

    def test_order_payment_needs_reference_and_is_counted_once(self):
        o=Order.objects.create(user=self.member,recipient_name='B',phone='00',address='HN',total_amount=95000)
        o.lines.create(product=self.product,name_snapshot='Bò',unit_price=95000,quantity=1)
        with self.assertRaises(ValueError): confirm_order(o,'paid',self.admin,'')
        confirm_order(o,'paid',self.admin,'MOCK-CONFIRMED-001')
        confirm_order(o,'paid',self.admin,'MOCK-CONFIRMED-001')
        self.assertEqual(FinanceEntry.objects.filter(verified=True).count(),1)
        self.assertEqual(finance_summary()['revenue'],95000)
        confirm_order(o,'fulfilled',self.admin,'MOCK-CONFIRMED-001')
        self.product.refresh_from_db();self.assertEqual(self.product.quantity_available,9)
        confirm_order(o,'fulfilled',self.admin,'MOCK-CONFIRMED-001')
        self.product.refresh_from_db();self.assertEqual(self.product.quantity_available,9)
        with self.assertRaises(ValueError):confirm_order(o,'paid',self.admin,'MOCK-CONFIRMED-001')

    def test_affiliate_click_not_a_sale(self):
        r=self.client.post(reverse('shop_partner',args=[self.product.pk]))
        self.assertEqual(r.status_code,302)
        self.assertEqual(r['Location'],'https://example.org/p/item')
        self.assertEqual(PartnerClick.objects.count(),1)
        self.assertEqual(PartnerConversion.objects.count(),0)
        self.assertEqual(finance_summary()['revenue'],0)

    def test_admin_can_record_verified_partner_commission(self):
        c=PartnerClick.objects.create(product=self.product)
        self.client.force_login(self.admin)
        r=self.client.post(reverse('commerce_admin_add',args=['hoa-hong']),{'click':c.pk,'partner_order_ref':'PARTNER-100','sale_amount':'100000','commission_amount':'5000','verified_at':'2026-12-01 12:00:00'})
        self.assertEqual(r.status_code,302)
        self.assertEqual(finance_summary()['revenue'],Decimal('5000'))
        self.assertEqual(finance_summary()['sources']['affiliate'],Decimal('5000'))

    def test_premium_request_then_manual_confirmation(self):
        plan=PremiumPlan.objects.create(name='Premium tháng',monthly_price=49000)
        self.client.force_login(self.member)
        r=self.client.post(reverse('premium_register',args=[plan.pk]))
        self.assertEqual(r.status_code,302)
        sub=PremiumSubscription.objects.get(user=self.member)
        self.assertFalse(active_premium(self.member));self.assertFalse(FinanceEntry.objects.exists())
        with self.assertRaises(ValueError):confirm_premium(sub,self.admin,'')
        confirm_premium(sub,self.admin,'PAY-99')
        self.assertTrue(active_premium(self.member))
        self.assertEqual(finance_summary()['revenue'],Decimal('49000'))
        with self.assertRaises(ValueError):confirm_premium(sub,self.admin,'PAY-99')

    def test_premium_no_banner(self):
        Banner.objects.create(title='Banner tài trợ',kind='ad',active=True)
        self.client.force_login(self.member)
        self.assertContains(self.client.get(reverse('shop')),'Banner tài trợ')
        plan=PremiumPlan.objects.create(name='Premium',monthly_price=49000)
        sub=PremiumSubscription.objects.create(user=self.member,plan=plan,amount_snapshot=49000)
        confirm_premium(sub,self.admin,'PAY_BANNER')
        self.assertNotContains(self.client.get(reverse('shop')),'Banner tài trợ')

    def test_only_superuser_can_edit_commerce(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse('commerce_admin_list',args=['san-pham'])).status_code,302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse('commerce_admin_list',args=['san-pham'])).status_code,302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse('commerce_admin_list',args=['san-pham'])).status_code,200)

    def test_products_and_suppliers_admin_crud(self):
        self.client.force_login(self.admin)
        resp=self.client.post(reverse('commerce_admin_add',args=['nha-cung-cap']),{'name':'Cơ sở sản xuất','contact':'','website':'','address':'','active':'on'})
        self.assertEqual(resp.status_code,302)
        self.assertTrue(Supplier.objects.filter(name='Cơ sở sản xuất').exists())

    def test_wheel_only_once_per_user_per_day(self):
        WheelPrize.objects.create(name='Chúc may mắn',weight=1)
        self.client.force_login(self.member)
        first=self.client.post(reverse('wheel_spin'))
        self.assertTrue(first.json()['ok'])
        second=self.client.post(reverse('wheel_spin'))
        self.assertEqual(second.status_code,400)
        self.assertEqual(WheelSpin.objects.filter(user=self.member).count(),1)

    def test_wheel_empty_returns_user_message(self):
        self.client.force_login(self.member)
        response=self.client.post(reverse('wheel_spin'))
        self.assertEqual(response.status_code,400)
        self.assertIn('chưa có',response.json()['message'])

    def test_finance_summary_only_verified(self):
        FinanceEntry.objects.create(direction='income',category='advertisement',amount=100000,verified=False)
        FinanceEntry.objects.create(direction='income',category='business',amount=10000000,verified=True)
        FinanceEntry.objects.create(direction='expense',category='operating',amount=3000000,verified=True)
        data=finance_summary()
        self.assertEqual(data['revenue'],10000000)
        self.assertEqual(data['expense'],3000000)
        self.assertEqual(data['profit'],7000000)

    def test_visitor_daily_not_repeated(self):
        self.client.get(reverse('shop'))
        self.client.get(reverse('shop'))
        self.assertEqual(VisitorDay.objects.count(),1)

    def test_nutrition_requires_verified_source_and_grams(self):
        self.assertIsNone(recipe_nutrition(self.recipe))
        fact=NutritionFact.objects.create(ingredient=self.ingredient,calories=200,protein=20,fat=10,carbohydrate=3,source='Nguồn kiểm thử',verified=False)
        self.assertIsNone(recipe_nutrition(self.recipe))
        fact.verified=True;fact.save()
        results=recipe_nutrition(self.recipe)
        self.assertEqual(results['calories'],Decimal('100.0'))

    def test_admin_dashboard_does_not_show_mock_numbers_as_actual(self):
        self.client.force_login(self.admin)
        r=self.client.get(reverse('commerce_admin_dashboard'))
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'MÔ PHỎNG CHO ĐỒ ÁN')
        self.assertContains(r,'Không phải số liệu thực tế')
        self.assertEqual(r.context['revenue'],0)

    def test_invalid_product_price_is_rejected(self):
        self.client.force_login(self.admin)
        resp=self.client.post(reverse('commerce_admin_add',args=['san-pham']),{
            'name':'Hàng lỗi','category':'ingredient','supplier':self.supplier.pk,'price':'-1000','unit':'g','quantity_available':1,'is_published':'on'})
        self.assertEqual(resp.status_code,200)
        self.assertFalse(Product.objects.filter(name='Hàng lỗi').exists())

class StaffPasswordRepairTests(TestCase):
    def setUp(self):
        self.admin=User.objects.create_superuser('superuser_test','su@example.test','StrongAdminTest987!')
        self.client.force_login(self.admin)
        self.fields={'username':'nhanvien_moi','email':'nv@example.test','first_name':'Ngọc','last_name':'An','role':'content','is_active':'on','password':'VeryStrongNewPass987!','password_confirm':'VeryStrongNewPass987!'}
    def test_employee_create_hash_password_and_login(self):
        r=self.client.post(reverse('console_employee_add'),self.fields)
        self.assertEqual(r.status_code,302)
        employee=User.objects.get(username='nhanvien_moi')
        self.assertTrue(employee.has_usable_password())
        self.assertNotEqual(employee.password,self.fields['password'])
        self.assertTrue(employee.check_password(self.fields['password']))
        self.client.logout()
        self.assertTrue(self.client.login(username='nhanvien_moi',password=self.fields['password']))
    def test_employee_password_mismatch_rejected(self):
        data=dict(self.fields,password_confirm='AnotherNotMatchingPassword987!')
        r=self.client.post(reverse('console_employee_add'),data)
        self.assertEqual(r.status_code,200)
        self.assertContains(r,'không trùng nhau')
        self.assertFalse(User.objects.filter(username='nhanvien_moi').exists())
    def test_employee_password_change_blank_preserves_old_password(self):
        r=self.client.post(reverse('console_employee_add'),self.fields)
        self.assertEqual(r.status_code,302)
        emp=User.objects.get(username='nhanvien_moi');old_hash=emp.password
        data=dict(self.fields,password='',password_confirm='')
        r=self.client.post(reverse('console_employee_edit',args=[emp.pk]),data)
        self.assertEqual(r.status_code,302)
        emp.refresh_from_db();self.assertEqual(emp.password,old_hash)
    def test_employee_is_not_granted_commerce_admin(self):
        self.client.post(reverse('console_employee_add'),self.fields)
        emp=User.objects.get(username='nhanvien_moi')
        self.client.force_login(emp)
        self.assertEqual(self.client.get(reverse('commerce_admin_dashboard')).status_code,302)

class AutoPlannerTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_user('planner_one',password='PlannerStrong!987')
        self.cat=Category.objects.create(name='Bữa thử',slug='bua-thu')
        for i in range(7):
            Recipe.objects.create(title=f'Món {i}',slug=f'mon-auto-{i}',summary='Thử',category=self.cat,budget=25000,servings=2)
        self.client.force_login(self.user)
    def test_weekly_auto_plan_and_no_duplicate(self):
        data={'days':'7','servings':'2','daily_budget':'150000','diet':''}
        r=self.client.post(reverse('auto_plan'),data)
        self.assertEqual(r.status_code,302)
        self.assertEqual(MealPlan.objects.filter(user=self.user).count(),21)
        self.client.post(reverse('auto_plan'),data)
        self.assertEqual(MealPlan.objects.filter(user=self.user).count(),21)
    def test_monthly_requires_premium(self):
        r=self.client.post(reverse('auto_plan'),{'days':'30','servings':'2','daily_budget':'150000'})
        self.assertEqual(MealPlan.objects.filter(user=self.user).count(),0)
        self.assertEqual(r.status_code,302)
    def test_monthly_premium_can_create(self):
        admin=User.objects.create_superuser('ap_admin','test@example.test','StrongTestPass!123')
        plan=PremiumPlan.objects.create(name='Test tháng',monthly_price=49000)
        sub=PremiumSubscription.objects.create(user=self.user,plan=plan,amount_snapshot=49000)
        confirm_premium(sub,admin,'DEMO_DOCUMENT_123')
        r=self.client.post(reverse('auto_plan'),{'days':'30','servings':'2','daily_budget':'150000'})
        self.assertEqual(r.status_code,302)
        self.assertEqual(MealPlan.objects.filter(user=self.user).count(),90)
