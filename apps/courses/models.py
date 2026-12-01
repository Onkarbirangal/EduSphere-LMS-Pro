from django.db import models
from django.conf import settings
from django.utils.text import slugify
from django.urls import reverse
from apps.institutes.models import Institute, Branch

class CourseCategory(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    icon = models.CharField(max_length=50, default='bi-laptop', help_text='Bootstrap Icon class, e.g. bi-code-slash')
    description = models.TextField(blank=True, null=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name_plural = 'Course Categories'
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Course(models.Model):
    class DeliveryMode(models.TextChoices):
        ONLINE = 'ONLINE', '100% Online'
        OFFLINE = 'OFFLINE', 'Offline Classroom'
        HYBRID = 'HYBRID', 'Hybrid (Online + Offline)'

    class Level(models.TextChoices):
        BEGINNER = 'BEGINNER', 'Beginner'
        INTERMEDIATE = 'INTERMEDIATE', 'Intermediate'
        ADVANCED = 'ADVANCED', 'Advanced'
        ALL_LEVELS = 'ALL_LEVELS', 'All Levels'

    class Language(models.TextChoices):
        ENGLISH = 'ENGLISH', 'English'
        MARATHI = 'MARATHI', 'Marathi'
        HINDI = 'HINDI', 'Hindi'
        BILINGUAL = 'BILINGUAL', 'Bilingual'

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=280, unique=True, blank=True)
    category = models.ForeignKey(CourseCategory, on_delete=models.SET_NULL, null=True, related_name='courses')
    instructor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='courses_taught'
    )
    co_instructors = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='co_taught_courses'
    )
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True, related_name='courses')
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True, related_name='courses')
    prerequisite_courses = models.ManyToManyField('self', symmetrical=False, blank=True, related_name='unlocks_courses')
    drip_enabled = models.BooleanField(default=False, help_text="Unlock lessons sequentially by enrollment days/date")
    access_duration_days = models.PositiveIntegerField(default=0, help_text="0 = Lifetime access")
    
    short_description = models.CharField(max_length=300, help_text="A catchy 1-2 sentence overview")
    description = models.TextField(help_text="Detailed course overview and syllabus description")
    thumbnail = models.ImageField(upload_to='courses/thumbnails/', blank=True, null=True)
    promo_video_url = models.URLField(blank=True, null=True, help_text="Internal promo video or HLS manifest URL")
    
    delivery_mode = models.CharField(max_length=20, choices=DeliveryMode.choices, default=DeliveryMode.ONLINE)
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.BEGINNER)
    language = models.CharField(max_length=20, choices=Language.choices, default=Language.ENGLISH)
    
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    discounted_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    is_free = models.BooleanField(default=False)
    
    duration_hours = models.PositiveIntegerField(default=10, help_text="Estimated completion time in hours")
    certificate_eligible = models.BooleanField(default=True)
    prerequisites = models.TextField(blank=True, null=True, help_text="Prerequisites or requirements")
    learning_outcomes = models.TextField(blank=True, null=True, help_text="What students will learn (one per line)")
    
    is_published = models.BooleanField(default=True)
    is_approved = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_featured', '-created_at']

    def __str__(self):
        return f"{self.title} ({self.get_delivery_mode_display()})"

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title)
            slug = base_slug
            counter = 1
            while Course.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def effective_price(self):
        if self.is_free or self.price == 0:
            return 0.00
        if self.discounted_price and self.discounted_price < self.price:
            return self.discounted_price
        return self.price

    @property
    def discount_percentage(self):
        if self.discounted_price and self.price > self.discounted_price:
            return int(((self.price - self.discounted_price) / self.price) * 100)
        return 0

    @property
    def thumbnail_url(self):
        if self.thumbnail and hasattr(self.thumbnail, 'url'):
            return self.thumbnail.url
        return '/static/images/course-default.jpg'

    @property
    def total_lessons_count(self):
        return Lesson.objects.filter(section__course=self).count()

    @property
    def total_enrolled_count(self):
        from apps.enrollments.models import Enrollment
        return Enrollment.objects.filter(course=self, status='ACTIVE').count()

    @property
    def average_rating(self):
        reviews = self.reviews.filter(is_approved=True)
        if not reviews.exists():
            return 5.0
        return round(reviews.aggregate(models.Avg('rating'))['rating__avg'] or 5.0, 1)

    @property
    def reviews_count(self):
        return self.reviews.filter(is_approved=True).count()


class CourseSection(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='sections')
    title = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.course.title} - Section: {self.title}"


class Lesson(models.Model):
    class LessonType(models.TextChoices):
        VIDEO = 'VIDEO', 'Recorded Video'
        PDF_NOTE = 'PDF_NOTE', 'PDF Document / Notes'
        ARTICLE = 'ARTICLE', 'Interactive Article'
        QUIZ = 'QUIZ', 'Quick Quiz'
        LIVE = 'LIVE', 'Live Session Reference'

    section = models.ForeignKey(CourseSection, on_delete=models.CASCADE, related_name='lessons')
    title = models.CharField(max_length=200)
    order = models.PositiveIntegerField(default=0)
    lesson_type = models.CharField(max_length=20, choices=LessonType.choices, default=LessonType.VIDEO)
    
    video_url = models.URLField(blank=True, null=True, help_text="Native HLS (.m3u8) or signed EduSphere MP4 stream URL")
    video_file = models.FileField(upload_to='lessons/videos/', blank=True, null=True)
    pdf_file = models.FileField(upload_to='lessons/pdfs/', blank=True, null=True)
    content = models.TextField(blank=True, null=True, help_text="Rich content or lecture transcript")
    
    duration_minutes = models.PositiveIntegerField(default=15)
    is_preview_allowed = models.BooleanField(default=False, help_text="Allow free preview before enrollment")
    is_published = models.BooleanField(default=True)
    release_days_after_enrollment = models.PositiveIntegerField(default=0, help_text="Drip schedule: days after enrollment")
    release_date = models.DateField(blank=True, null=True, help_text="Optional fixed release date")
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"{self.section.course.title} -> {self.title} ({self.get_lesson_type_display()})"


class CourseReview(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='course_reviews')
    rating = models.PositiveSmallIntegerField(default=5, choices=[(i, f'{i} Stars') for i in range(1, 6)])
    comment = models.TextField()
    is_approved = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('course', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.course.title} ({self.rating}★)"


class Wishlist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='wishlist_items')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='in_wishlists')
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'course')

    def __str__(self):
        return f"{self.user.username} wishlist: {self.course.title}"


class Coupon(models.Model):
    code = models.CharField(max_length=50, unique=True)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='coupons')
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True, related_name='coupons')
    discount_percent = models.PositiveIntegerField(default=10)
    max_discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=500.00)
    valid_from = models.DateField()
    valid_to = models.DateField()
    max_uses = models.PositiveIntegerField(default=100)
    current_uses = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.code} ({self.discount_percent}% off)"


class LearningPath(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True, related_name='learning_paths')
    description = models.TextField()
    target_role = models.CharField(max_length=120, blank=True, null=True, help_text="e.g. Full Stack AI Engineer")
    estimated_weeks = models.PositiveIntegerField(default=12)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class LearningPathItem(models.Model):
    learning_path = models.ForeignKey(LearningPath, on_delete=models.CASCADE, related_name='items')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='learning_path_items')
    order = models.PositiveIntegerField(default=1)
    is_mandatory = models.BooleanField(default=True)

    class Meta:
        ordering = ['order']
        unique_together = ('learning_path', 'course')

    def __str__(self):
        return f"{self.learning_path.title} #{self.order}: {self.course.title}"


class CourseBundle(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True, related_name='course_bundles')
    description = models.TextField()
    courses = models.ManyToManyField(Course, related_name='bundles')
    bundle_price = models.DecimalField(max_digits=10, decimal_places=2)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} (₹{self.bundle_price})"


class CourseVersion(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='versions')
    version_number = models.CharField(max_length=20, default='1.0')
    changelog = models.TextField()
    published_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    is_current = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.course.title} v{self.version_number}"
