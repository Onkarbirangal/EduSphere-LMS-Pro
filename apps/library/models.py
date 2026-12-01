from django.db import models
from django.conf import settings
from django.utils.text import slugify

class BookCategory(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True, null=True)

    class Meta:
        verbose_name_plural = 'Book Categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Book(models.Model):
    class BookType(models.TextChoices):
        DIGITAL = 'DIGITAL', 'E-Book / PDF'
        EPUB = 'EPUB', 'EPUB Digital Book'
        AUDIOBOOK = 'AUDIOBOOK', 'Audiobook (MP3/M4B)'
        PHYSICAL = 'PHYSICAL', 'Physical Printed Book'
        BOTH = 'BOTH', 'Digital & Physical Available'

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    author = models.CharField(max_length=200)
    publisher = models.CharField(max_length=200, blank=True, null=True)
    isbn = models.CharField(max_length=50, blank=True, null=True)
    edition = models.CharField(max_length=50, blank=True, null=True)
    language = models.CharField(max_length=50, default='English')
    subject = models.CharField(max_length=100, blank=True, null=True)
    category = models.ForeignKey(BookCategory, on_delete=models.SET_NULL, null=True, related_name='books')
    
    book_type = models.CharField(max_length=15, choices=BookType.choices, default=BookType.PHYSICAL)
    cover_image = models.ImageField(upload_to='books/covers/', blank=True, null=True)
    description = models.TextField()
    
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    stock_quantity = models.PositiveIntegerField(default=10)
    pages = models.PositiveIntegerField(default=200)
    published_year = models.PositiveIntegerField(default=2025)
    
    digital_file = models.FileField(upload_to='books/digital/', blank=True, null=True)
    audiobook_file = models.FileField(upload_to='books/audio/', blank=True, null=True)
    copyright_license = models.CharField(max_length=120, default='Institute Licensed Copy - Do Not Redistribute')
    is_available_for_loan = models.BooleanField(default=True)
    is_for_sale = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.title} by {self.author} ({self.get_book_type_display()})"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    @property
    def cover_url(self):
        if self.cover_image and hasattr(self.cover_image, 'url'):
            return self.cover_image.url
        return '/static/images/book-default.jpg'

    @property
    def in_stock(self):
        return self.stock_quantity > 0 or self.book_type == self.BookType.DIGITAL


class LibraryIssue(models.Model):
    class Status(models.TextChoices):
        ISSUED = 'ISSUED', 'Issued'
        RETURNED = 'RETURNED', 'Returned'
        OVERDUE = 'OVERDUE', 'Overdue'
        LOST = 'LOST', 'Lost'

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='issue_records')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='borrowed_books')
    issue_date = models.DateField(auto_now_add=True)
    due_date = models.DateField()
    return_date = models.DateField(blank=True, null=True)
    
    fine_amount = models.DecimalField(max_digits=6, decimal_places=2, default=0.00)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ISSUED)
    remarks = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['-issue_date']

    def __str__(self):
        return f"{self.book.title} issued to {self.user.username} (Due: {self.due_date})"


class BookOrder(models.Model):
    class PaymentStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PAID = 'PAID', 'Paid'
        FAILED = 'FAILED', 'Failed'
        REFUNDED = 'REFUNDED', 'Refunded'

    class OrderStatus(models.TextChoices):
        PLACED = 'PLACED', 'Order Placed'
        PROCESSING = 'PROCESSING', 'Processing'
        SHIPPED = 'SHIPPED', 'Shipped'
        DELIVERED = 'DELIVERED', 'Delivered'
        CANCELLED = 'CANCELLED', 'Cancelled'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='book_orders')
    order_number = models.CharField(max_length=60, unique=True)
    
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    shipping_address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    phone = models.CharField(max_length=20)
    
    payment_status = models.CharField(max_length=15, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    order_status = models.CharField(max_length=15, choices=OrderStatus.choices, default=OrderStatus.PLACED)
    tracking_number = models.CharField(max_length=100, blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Order #{self.order_number} by {self.user.username} - ₹{self.total_amount}"


class BookOrderItem(models.Model):
    order = models.ForeignKey(BookOrder, on_delete=models.CASCADE, related_name='items')
    book = models.ForeignKey(Book, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.quantity}x {self.book.title} (Order {self.order.order_number})"


class BookReservation(models.Model):
    class Status(models.TextChoices):
        RESERVED = 'RESERVED', 'Reserved / Waiting'
        READY = 'READY', 'Ready for Pickup'
        FULFILLED = 'FULFILLED', 'Issued / Fulfilled'
        CANCELLED = 'CANCELLED', 'Cancelled'

    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='reservations')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='book_reservations')
    reserved_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RESERVED)

    def __str__(self):
        return f"Reservation: {self.book.title} by {self.user.username}"


class LibraryFine(models.Model):
    issue = models.ForeignKey(LibraryIssue, on_delete=models.CASCADE, related_name='fines')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='library_fines')
    amount = models.DecimalField(max_digits=8, decimal_places=2)
    reason = models.CharField(max_length=200, default='Late Return Fine')
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Fine ₹{self.amount} - {self.user.username} ({'Paid' if self.is_paid else 'Unpaid'})"


class BookReadingProgress(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='reading_progress')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='book_reading_progress')
    current_page = models.PositiveIntegerField(default=1)
    bookmark_note = models.CharField(max_length=255, blank=True, null=True)
    progress_percent = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('book', 'user')

    def __str__(self):
        return f"{self.user.username} reading {self.book.title} ({self.progress_percent}%)"
