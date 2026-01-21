from django.db import models
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.contrib.auth.hashers import make_password
from django.conf import settings
import os
from django.utils import timezone



def temp_directory_path(instance, filename):
    """Save files temporarily in a 'temp' folder."""
    ext = filename.split('.')[-1]
    return f"temp/{filename.split('.')[0]}.{ext}"


class Role(models.Model):
    role_id = models.AutoField(primary_key=True)
    role_name = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.role_id}"




class User(models.Model):
    user_id = models.AutoField(primary_key=True)
    roles = models.ManyToManyField('Role')
    username = models.CharField(max_length=255,null=True, blank=True)
    password = models.CharField(max_length=255)
    first_name = models.CharField(max_length=255)
    last_name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    phone_number = models.CharField(max_length=15, unique=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=20, null=True, blank=True)
    image = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    city = models.CharField(max_length=255, blank=True, null=True)
    state = models.CharField(max_length=255, blank=True, null=True)
    country = models.CharField(max_length=255, blank=True, null=True)
    pin_code = models.CharField(max_length=20, blank=True, null=True)
    status = models.CharField(max_length=100, default='inactive')
    marital_status = models.CharField(max_length=50, blank=True, null=True)

    pan_number = models.CharField(max_length=10, blank=True, null=True)
    aadhaar_number = models.CharField(max_length=12, blank=True, null=True)

    # === New upload fields ===
    aadhaar_front = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    aadhaar_back = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    nominee_aadhaar_front = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    nominee_aadhaar_back = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    pan_front = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    pan_back = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    bank_passbook = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    cancelled_cheque = models.ImageField(upload_to=temp_directory_path, blank=True, null=True)
    # ========================

    kyc_status = models.CharField(max_length=100, blank=True, null=True)
    account_holder_name = models.CharField(max_length=255, blank=True, null=True)
    bank_name = models.CharField(max_length=255, blank=True, null=True)
    branch_name = models.CharField(max_length=255, blank=True, null=True)
    account_number = models.CharField(max_length=100, blank=True, null=True)
    account_type = models.CharField(max_length=100, blank=True, null=True)
    ifsc_code = models.CharField(max_length=60, blank=True, null=True)
    nominee_reference_to = models.CharField(max_length=255, blank=True, null=True)
    nominee_relationship = models.CharField(max_length=255, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    #referral_id = models.CharField(max_length=255,  blank=True, null=True)
    referral_id = models.CharField(max_length=255, unique=True, blank=True, null=True)
    referred_by = models.CharField(max_length=255, blank=True, null=True)
    level_no = models.PositiveIntegerField(default=0)

    def set_roles(self, roles):
        """Temporarily store roles to set after save."""
        self._roles_data = roles

    def save(self, *args, **kwargs):
        new_user = not self.pk
        # Set level_no based on referred_by
        if self.referred_by:
            try:
                referring_user = User.objects.get(referral_id=self.referred_by)
                self.level_no = (referring_user.level_no or 0) + 1
            except User.DoesNotExist:
                self.level_no = 0
        else:
            self.level_no = 0

        # Handle file cleanup if updating
        if self.pk:
            existing_user = User.objects.get(pk=self.pk)
            for file_field in [
                'image', 'aadhaar_front', 'aadhaar_back',
                'nominee_aadhaar_front','nominee_aadhaar_back',
                'pan_front', 'pan_back',
                'bank_passbook', 'cancelled_cheque'
            ]:
                new_file = getattr(self, file_field)
                old_file = getattr(existing_user, file_field)
                if new_file and old_file and old_file.name != new_file.name:
                    old_file_path = os.path.join(settings.MEDIA_ROOT, old_file.name)
                    if os.path.exists(old_file_path):
                        os.remove(old_file_path)

        # Hash password if not already hashed
        if self.pk:
            existing_user = User.objects.get(pk=self.pk)
            if self.password != existing_user.password and not self.password.startswith('pbkdf2_sha256$'):
                self.password = make_password(self.password)
        else:
            if not self.password.startswith('pbkdf2_sha256$'):
                self.password = make_password(self.password)

        super().save(*args, **kwargs)

        # Move files to user folder
        self.move_files_to_user_folder()

        # Assign roles if provided
        if hasattr(self, '_roles_data'):
            self.roles.set(self._roles_data)

    def move_files_to_user_folder(self):
        """Move files from temp folder to user_id folder after user creation."""
        for file_field in [
            'image', 'aadhaar_front', 'aadhaar_back','nominee_aadhaar_front','nominee_aadhaar_back',
            'pan_front', 'pan_back',
            'bank_passbook', 'cancelled_cheque'
        ]:
            file_instance = getattr(self, file_field)
            if file_instance:
                old_path = file_instance.name
                ext = old_path.split('.')[-1]
                new_path = f"{self.user_id}/{file_field}.{ext}"
                if old_path.startswith("temp/") and old_path != new_path:
                    with default_storage.open(old_path, 'rb') as file_content:
                        default_storage.save(new_path, ContentFile(file_content.read()))
                    default_storage.delete(old_path)
                    setattr(self, file_field, new_path)
                    super().save(update_fields=[file_field])

    def delete(self, *args, **kwargs):
        """Delete the user's folder and all files inside it when the user is deleted."""
        user_folder = os.path.join(settings.MEDIA_ROOT, str(self.user_id))
        if os.path.exists(user_folder) and os.path.isdir(user_folder):
            for file_name in os.listdir(user_folder):
                file_path = os.path.join(user_folder, file_name)
                if os.path.isfile(file_path):
                    os.remove(file_path)
            os.rmdir(user_folder)
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.user_id}"




class Department(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name
    

# class Meeting(models.Model):
#     MEETING_STATUS = [
#         ("scheduled", "Scheduled"),
#         ("completed", "Completed"),
#         ("cancelled", "Cancelled"),
#     ]

#     meeting_id = models.AutoField(primary_key=True)

#     users = models.ManyToManyField(User, related_name="meetings")

#     title = models.CharField(max_length=255)
#     scheduled_date = models.DateField()
#     scheduled_time = models.TimeField()
#     meeting_link = models.URLField(blank=True, null=True)

#     created_by = models.ForeignKey(
#         User, on_delete=models.SET_NULL, null=True, related_name="meetings_created"
#     )

#     status = models.CharField(max_length=20, choices=MEETING_STATUS, default="scheduled")
#     notes = models.TextField(blank=True, null=True)

#     reminder_sent = models.BooleanField(default=False)
#     created_at = models.DateTimeField(auto_now_add=True)

#     def __str__(self):
#         return self.title







class MeetingRequest(models.Model):
    request_id = models.AutoField(primary_key=True)
    user_id = models.ForeignKey(User, on_delete=models.CASCADE, related_name='agent_requests',blank=True, null=True)
    referral_id = models.CharField(max_length=255, blank=True, null=True)
    name = models.CharField(max_length=200)
    email = models.EmailField()
    department = models.ForeignKey(Department,on_delete=models.CASCADE,null=True,blank=True)
    requested_date = models.DateField()
    requested_time = models.TimeField()
    is_scheduled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} → {self.department.name} on {self.requested_date}"
    






class ScheduledMeeting(models.Model):
    scheduled_meeting_id = models.AutoField(primary_key=True)
    request = models.OneToOneField(MeetingRequest, on_delete=models.CASCADE)
    user_id = models.ForeignKey(User, on_delete=models.CASCADE, related_name='agent_scheduled_meetings',blank=True, null=True)
    referral_id = models.CharField(max_length=20, blank=True, null=True)
    name = models.CharField(max_length=200,blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    #profile_type = models.CharField(max_length=200,blank=True, null=True)
    department = models.ForeignKey(Department,on_delete=models.CASCADE,null=True,blank=True)
    scheduled_date = models.DateField(blank=True, null=True)
    scheduled_time = models.TimeField(blank=True, null=True)
    meeting_link = models.URLField(blank=True, null=True)
    scheduled_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='scheduled_meetings')
    status_choices = [
        ('scheduled', 'Scheduled'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ]
    status = models.CharField(max_length=20, choices=status_choices)
    notes = models.TextField(blank=True, null=True)
    reminder_sent = models.BooleanField(default=False,blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)


    def __str__(self):
        return f"{self.request.user_id} with {self.request.department.name} on {self.scheduled_date}"







class Lead(models.Model):
    id = models.AutoField(primary_key=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    email = models.EmailField()
    phone_number = models.CharField(max_length=15)
    message = models.TextField(blank=True,null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.id}"


class CarouselItem(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='carousel/')
    link = models.URLField(blank=True)
    order = models.PositiveIntegerField(default=0)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return self.title





  
class TrainingMaterial(models.Model):
    title = models.CharField(max_length=255, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    video = models.FileField(upload_to='training_materials/')
    department = models.ForeignKey(Department, on_delete=models.CASCADE,null=True,blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title
  



class HowItWorks(models.Model):
    title = models.CharField(max_length=255,blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    video_url = models.URLField()
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return self.title
    

class Phonenumber(models.Model):
    name = models.CharField(max_length=255,blank=True, null=True)
    phone_number = models.CharField(max_length=16,blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.id}"
    

class Category(models.Model):
    CATEGORY_LEVELS = (
        ('global', 'Global'),
        ('business', 'Business'),
        ('product', 'Product'),
    )

    category_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True)

    level = models.CharField(
        max_length=20,
        choices=CATEGORY_LEVELS
    )

    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='children'
    )

    icon = models.ImageField(upload_to='category_icons/', blank=True, null=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.level})"





def business_file_upload_to(instance, filename):
    """
    Save business logo/documents in a folder specific to the user_id.
    Example: business/<user_id>/<filename>
    """
    user_id = instance.user_id.user_id  # FK to User
    return f'business/{user_id}/{filename}'


class Business(models.Model):
    business_id = models.AutoField(primary_key=True)
    user_id = models.ForeignKey(User, on_delete=models.CASCADE, related_name='businesses')
    business_name = models.CharField(max_length=255, unique=True)
    business_type = models.CharField(max_length=100)  # Free text instead of choices
    description = models.TextField(blank=True, null=True)
    website = models.URLField(blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    logo = models.ImageField(upload_to=business_file_upload_to, blank=True, null=True)
    documents = models.FileField(upload_to=business_file_upload_to, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    offer_title = models.CharField(max_length=255,blank=True, null=True)
    offer_description = models.TextField(blank=True, null=True)
    # Commissions
    company_commission = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)
    distribution_commission = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)

    categories = models.ManyToManyField(
        Category,
        limit_choices_to={'level': 'business'},
        related_name='businesses',blank=True, null=True
    )

    def __str__(self):
        return f"{self.business_name} (User ID: {self.user_id})"
    




class Offer(models.Model):
    OFFER_TYPES = [
        ('discount_percent', 'Discount Percentage'),
        ('discount_flat', 'Flat Discount'),
        ('buy_x_get_y', 'Buy X Get Y'),
        ('free_gift', 'Free Gift'),
    ]

    offer_type = models.CharField(max_length=30, choices=OFFER_TYPES)
    value = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    x_quantity = models.PositiveIntegerField(null=True, blank=True)
    y_quantity = models.PositiveIntegerField(null=True, blank=True)
    description = models.CharField(max_length=255, blank=True, null=True)
    user_id = models.ForeignKey(User, on_delete=models.CASCADE, related_name='offers',blank=True, null=True)

    # NEW FIELDS
    start_date = models.DateField()
    end_date = models.DateField()
    is_active = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        """Automatically deactivate offer after end date"""
        today = timezone.now().date()

        # Start date in the future → keep inactive until date comes
        if self.start_date > today:
            self.is_active = False
        
        # End date passed → automatically deactivate
        elif self.end_date < today:
            self.is_active = False

        # Within range → remain active
        else:
            self.is_active = True

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_offer_type_display()} - {self.description or ''}"







class Product(models.Model):
    # Agent / Business Details
    agent_id = models.ForeignKey('User', on_delete=models.CASCADE, related_name='agent')
    business_id = models.ForeignKey('Business', on_delete=models.CASCADE, related_name='product')

    # Product Details
    product_name = models.CharField(max_length=255)
    #sku = models.CharField(max_length=100, unique=True, verbose_name="Stock Keeping Unit")
    description = models.TextField(blank=True, null=True)

    # Pricing & Tax Details
    mrp = models.DecimalField(max_digits=12, decimal_places=2)
    selling_price = models.DecimalField(max_digits=12, decimal_places=2,blank=True, null=True)
    
    #units = models.PositiveIntegerField(default=0)
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    
    cgst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    cgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    
    sgst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    sgst_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)

    # Stock & Image
    available_qty = models.PositiveIntegerField(default=0)
    stock = models.PositiveIntegerField(default=0)

    product_image = models.ImageField(upload_to='products/', blank=True, null=True)

    # Commissions
    company_commission = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)
    distribution_commission = models.DecimalField(max_digits=15, decimal_places=2, default=0.00)
    product_commission = models.DecimalField(max_digits=15, decimal_places=2,blank=True, null=True)   

    # OFFER APPLIED HERE 🔽
    offer = models.ForeignKey(
        'Offer',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products"
    )

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        limit_choices_to={'level': 'product'},blank=True, null=True
    )

    view_count = models.PositiveIntegerField(default=0)

    # Meta Information
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.product_name}"


    # ▶ Apply Offer Logic Automatically
    def apply_offer(self):
        """
        Calculates final selling price based on offer type.
        """
        if not self.offer or not self.offer.is_active:
            return float(self.mrp)

        offer = self.offer

        # 1️⃣ Discount Percentage
        if offer.offer_type == "discount_percent" and offer.value:
            return float(self.mrp) - (float(self.mrp) * float(offer.value) / 100)

        # 2️⃣ Flat Discount
        if offer.offer_type == "discount_flat" and offer.value:
            return max(float(self.mrp) - float(offer.value), 0)

        # 3️⃣ Buy X Get Y
        if offer.offer_type == "buy_x_get_y":
            if offer.x_quantity and offer.y_quantity:
                # Effective discount based on free units
                free_ratio = offer.y_quantity / offer.x_quantity
                discount = float(self.mrp) * free_ratio
                return float(self.mrp) - discount

        # 4️⃣ Free Gift (price remains same)
        if offer.offer_type == "free_gift":
            return float(self.mrp)

        return float(self.mrp)


    # Auto-update selling_price when saved
    def save(self, *args, **kwargs):
        self.selling_price = self.apply_offer()
        self.stock=self.available_qty
        super().save(*args, **kwargs)



from property.models import *   

class Like(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    property = models.ForeignKey(Property, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.id}"

class Wishlist(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    property = models.ForeignKey(Property, on_delete=models.CASCADE,blank=True, null=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE,blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self):
        return f"{self.id}"


class ChatKeyword(models.Model):
    keyword = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.keyword


class ChatResponse(models.Model):
    # question_number = models.PositiveIntegerField(unique=True)
    question = models.CharField(max_length=255)
    answer = models.TextField()

    def __str__(self):
        return f"{self.id}"


class SiteVisit(models.Model):
    """
    Model to store details of a property site visit.
    """
    date = models.DateField(default=timezone.now)
    time = models.TimeField(default=timezone.now)
    # Agent Details
    agent_id = models.ForeignKey(User, on_delete=models.CASCADE, related_name='agent_site_visit')
    user_id = models.ForeignKey(User, on_delete=models.CASCADE, related_name='user_site_visit',blank=True, null=True)
    # Site Details
    site_name = models.CharField(max_length=100)
    site_owner_name = models.CharField(max_length=100)
    site_owner_mobile_number = models.CharField(max_length=15)
    site_owner_email = models.EmailField(blank=True, null=True)
    site_location = models.CharField(max_length=255)
    site_photo = models.ImageField(upload_to='site_visits', blank=True, null=True)
    # Customer Details
    customer_name = models.CharField(max_length=100)
    customer_mobile_number = models.CharField(max_length=15)
    remarks = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Site Visit"
        verbose_name_plural = "Site Visits"
        ordering = ["-date", "-time"]

    def __str__(self):
        return f"{self.customer_name} - {self.site_name} ({self.date})"







class ReferralPrefix(models.Model):
    prefix = models.CharField(max_length=3)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.prefix










class DeletedUserLog(models.Model):
    user_id = models.IntegerField()
    old_username = models.CharField(max_length=255, null=True, blank=True)
    old_first_name = models.CharField(max_length=255, null=True, blank=True)
    old_last_name = models.CharField(max_length=255, null=True, blank=True)
    old_email = models.CharField(max_length=255, null=True, blank=True)
    old_phone = models.CharField(max_length=20, null=True, blank=True)
    deleted_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Deleted User Log: {self.user_id}"




# class Cart(models.Model):
#     user = models.ForeignKey(User, on_delete=models.CASCADE,related_name='user_cart')

#     # Either product or property (Only one will be filled)
#     product = models.ForeignKey(
#         Product, on_delete=models.CASCADE, null=True, blank=True
#     )
#     property = models.ForeignKey(
#         Property, on_delete=models.CASCADE, null=True, blank=True
#     )

#     quantity = models.PositiveIntegerField(default=1)
#     price = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)

#     created_at = models.DateTimeField(auto_now_add=True)

#     def __str__(self):
#         if self.product:
#             return f"Cart - {self.user} - Product: {self.product.product_name}"
#         if self.property:
#             return f"Cart - {self.user} - Property: {self.property.title}"
#         return "Cart Item"

#     def get_item_price(self):
#         """Auto fetch price based on product/property."""
#         if self.product:
#             return self.product.selling_price  # Already offer-adjusted
#         if self.property:
#             return self.property.price
#         return 0

#     def save(self, *args, **kwargs):
#         self.price = self.get_item_price()
#         super().save(*args, **kwargs)


from django.core.exceptions import ValidationError

class Cart(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='user_cart'
    )

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )

    property_item = models.ForeignKey(   # ✅ RENAMED
        Property,
        on_delete=models.CASCADE,
        null=True,
        blank=True
    )

    quantity = models.PositiveIntegerField(
        default=1,
        help_text="Applicable only for product"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'product'],
                name='unique_product_cart'
            )
        ]

    def clean(self):
        if not self.product and not self.property_item:
            raise ValidationError("Cart item must have either product or property.")

        if self.product and self.property_item:
            raise ValidationError("Cart item cannot have both product and property.")

        if self.property_item and self.quantity != 1:
            raise ValidationError("Property quantity must be 1.")

        if self.product and self.quantity < 1:
            raise ValidationError("Product quantity must be at least 1.")

    def get_item_price(self):
        if self.product:
            return self.product.selling_price
        if self.property_item:
            return self.property_item.price
        return 0

    @property
    def subtotal(self):   # ✅ NOW WORKS
        return self.get_item_price() * self.quantity

    def __str__(self):
        if self.product:
            return f"{self.user} - {self.product.product_name} x {self.quantity}"
        return f"{self.user} - Property: {self.property_item.title}"
