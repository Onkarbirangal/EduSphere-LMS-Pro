from django.db import models
from django.conf import settings
from apps.courses.models import Course
from apps.batches.models import Batch

class Subject(models.Model):
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50, unique=True)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.name} ({self.code})"


class Topic(models.Model):
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='topics')
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"{self.subject.code} - {self.name}"


class QuestionBank(models.Model):
    title = models.CharField(max_length=200)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='question_banks')
    description = models.TextField(blank=True, null=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='question_banks')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.title} ({self.subject.name})"


class Question(models.Model):
    class QuestionType(models.TextChoices):
        MCQ_SINGLE = 'MCQ_SINGLE', 'Multiple Choice (Single Answer)'
        MCQ_MULTIPLE = 'MCQ_MULTIPLE', 'Multiple Choice (Multiple Answers)'
        TRUE_FALSE = 'TRUE_FALSE', 'True / False'
        FILL_BLANKS = 'FILL_BLANKS', 'Fill in the Blanks'
        SHORT_ANSWER = 'SHORT_ANSWER', 'Short Answer'
        DESCRIPTIVE = 'DESCRIPTIVE', 'Long Descriptive Answer'
        MATCH_FOLLOWING = 'MATCH_FOLLOWING', 'Match the Following'
        CODING = 'CODING', 'Programming / Coding Question'

    class Difficulty(models.TextChoices):
        EASY = 'EASY', 'Easy'
        MEDIUM = 'MEDIUM', 'Medium'
        HARD = 'HARD', 'Hard'

    question_bank = models.ForeignKey(QuestionBank, on_delete=models.SET_NULL, null=True, blank=True, related_name='questions')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='questions')
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name='questions')
    
    question_text = models.TextField()
    question_image = models.ImageField(upload_to='questions/', blank=True, null=True)
    question_type = models.CharField(max_length=20, choices=QuestionType.choices, default=QuestionType.MCQ_SINGLE)
    
    marks = models.DecimalField(max_digits=5, decimal_places=2, default=1.00)
    negative_marks = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    difficulty = models.CharField(max_length=15, choices=Difficulty.choices, default=Difficulty.MEDIUM)
    
    correct_text_answer = models.TextField(blank=True, null=True, help_text="For Fill-in-the-blanks or exact match")
    explanation = models.TextField(blank=True, null=True, help_text="Solution explanation shown after exam review")
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"[{self.get_question_type_display()}] {self.question_text[:70]}..."


class QuestionOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    option_text = models.CharField(max_length=500)
    option_image = models.ImageField(upload_to='questions/options/', blank=True, null=True)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return f"Option: {self.option_text} ({'Correct' if self.is_correct else 'Wrong'})"


class Examination(models.Model):
    class ExamType(models.TextChoices):
        ONLINE = 'ONLINE', 'Online Computer-Based Exam'
        OFFLINE = 'OFFLINE', 'Offline Paper Classroom Exam'
        HYBRID = 'HYBRID', 'Hybrid Examination'
        MOCK = 'MOCK', 'Mock Test'
        PRACTICE = 'PRACTICE', 'Practice Test'
        COMPETITIVE = 'COMPETITIVE', 'Competitive Exam'
        CODING = 'CODING', 'Coding Assessment'
        DESCRIPTIVE = 'DESCRIPTIVE', 'Descriptive Exam'

    title = models.CharField(max_length=255)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='examinations')
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name='examinations')
    subject = models.ForeignKey(Subject, on_delete=models.SET_NULL, null=True, blank=True)
    exam_type = models.CharField(max_length=20, choices=ExamType.choices, default=ExamType.ONLINE)
    exam_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)
    auto_submit = models.BooleanField(default=True)
    
    total_marks = models.DecimalField(max_digits=6, decimal_places=2, default=100.00)
    passing_marks = models.DecimalField(max_digits=6, decimal_places=2, default=40.00)
    duration_minutes = models.PositiveIntegerField(default=60)
    
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    instructions = models.TextField(default="Read all questions carefully. Do not refresh or leave the examination tab.")
    
    randomize_questions = models.BooleanField(default=False)
    randomize_options = models.BooleanField(default=False)
    max_attempts = models.PositiveIntegerField(default=1)
    
    is_published = models.BooleanField(default=True)
    is_result_published = models.BooleanField(default=True)
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-start_time']

    def __str__(self):
        return f"{self.title} - {self.course.title} ({self.total_marks} Marks)"

    @property
    def questions_count(self):
        return self.exam_questions.count()


class ExamQuestion(models.Model):
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name='exam_questions')
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='exam_instances')
    order = models.PositiveIntegerField(default=0)
    marks_override = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)

    class Meta:
        ordering = ['order', 'id']
        unique_together = ('examination', 'question')

    def __str__(self):
        return f"{self.examination.title} - Q{self.order}: {self.question.question_text[:40]}"


class ExamAttempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        SUBMITTED = 'SUBMITTED', 'Submitted'
        EVALUATED = 'EVALUATED', 'Evaluated'
        TIMED_OUT = 'TIMED_OUT', 'Timed Out'

    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exam_attempts')
    attempt_number = models.PositiveIntegerField(default=1)
    
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(blank=True, null=True)
    time_spent_seconds = models.PositiveIntegerField(default=0)
    
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS)
    total_score = models.DecimalField(max_digits=6, decimal_places=2, default=0.00)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    is_passed = models.BooleanField(default=False)
    
    suspicious_tab_switches = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-started_at']

    def __str__(self):
        return f"{self.student.username} - {self.examination.title} (Attempt #{self.attempt_number})"

    def calculate_results(self):
        from decimal import Decimal
        total_score = Decimal('0.00')
        for ans in self.answers.select_related('question').prefetch_related('selected_options').all():
            q = ans.question
            if q.question_type in (Question.QuestionType.MCQ_SINGLE, Question.QuestionType.TRUE_FALSE):
                selected = ans.selected_options.first()
                if selected and selected.is_correct:
                    ans.marks_obtained = q.marks
                elif selected and not selected.is_correct:
                    ans.marks_obtained = -abs(q.negative_marks)
                else:
                    ans.marks_obtained = Decimal('0.00')
                ans.is_evaluated = True
                ans.save()
            elif q.question_type == Question.QuestionType.MCQ_MULTIPLE:
                correct_ids = set(q.options.filter(is_correct=True).values_list('id', flat=True))
                chosen_ids = set(ans.selected_options.values_list('id', flat=True))
                if chosen_ids and chosen_ids == correct_ids:
                    ans.marks_obtained = q.marks
                elif chosen_ids and chosen_ids.issubset(correct_ids):
                    ratio = Decimal(len(chosen_ids)) / Decimal(max(1, len(correct_ids)))
                    ans.marks_obtained = round(q.marks * ratio, 2)
                elif chosen_ids:
                    ans.marks_obtained = -abs(q.negative_marks)
                else:
                    ans.marks_obtained = Decimal('0.00')
                ans.is_evaluated = True
                ans.save()
            elif q.question_type in (Question.QuestionType.FILL_BLANKS, Question.QuestionType.MATCH_FOLLOWING):
                if q.correct_text_answer and ans.text_answer and q.correct_text_answer.strip().lower() == ans.text_answer.strip().lower():
                    ans.marks_obtained = q.marks
                else:
                    ans.marks_obtained = Decimal('0.00')
                ans.is_evaluated = True
                ans.save()
            total_score += Decimal(str(ans.marks_obtained or 0))

        self.total_score = max(Decimal('0.00'), total_score)
        if self.examination.total_marks > 0:
            self.percentage = round((self.total_score / Decimal(str(self.examination.total_marks))) * Decimal('100'), 2)
        else:
            self.percentage = Decimal('0.00')
        self.is_passed = self.total_score >= self.examination.passing_marks
        self.status = self.Status.EVALUATED
        self.save()
        return self.total_score


class StudentAnswer(models.Model):
    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_options = models.ManyToManyField(QuestionOption, blank=True)
    text_answer = models.TextField(blank=True, null=True)
    marks_obtained = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    is_evaluated = models.BooleanField(default=False)
    teacher_remarks = models.TextField(blank=True, null=True)

    def __str__(self):
        return f"Ans by {self.attempt.student.username} for Q{self.question.id}"


class ExamResult(models.Model):
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name='results')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exam_results')
    score = models.DecimalField(max_digits=6, decimal_places=2)
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    grade = models.CharField(max_length=10, default='A')
    rank = models.PositiveIntegerField(default=1)
    is_passed = models.BooleanField(default=True)
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('examination', 'student')
        ordering = ['-score']

    def __str__(self):
        return f"{self.student.username} Result: {self.score}/{self.examination.total_marks} ({self.grade})"


class ExamHall(models.Model):
    name = models.CharField(max_length=120)
    building = models.CharField(max_length=120, default='Main Academic Block')
    capacity = models.PositiveIntegerField(default=60)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.building}, Cap {self.capacity})"


class SeatingAllocation(models.Model):
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name='seating_allocations')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='exam_seats')
    hall = models.ForeignKey(ExamHall, on_delete=models.CASCADE, related_name='allocations')
    seat_number = models.CharField(max_length=30)
    invigilator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='invigilated_seats')

    class Meta:
        unique_together = ('examination', 'student')


class ExamAdmitCard(models.Model):
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name='admit_cards')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='admit_cards')
    admit_number = models.CharField(max_length=60, unique=True)
    seat_allocation = models.OneToOneField(SeatingAllocation, on_delete=models.SET_NULL, null=True, blank=True)
    is_eligible = models.BooleanField(default=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('examination', 'student')

    def __str__(self):
        return f"Admit Card {self.admit_number} - {self.student.username}"


class RevaluationRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Revaluation'
        UPDATED = 'UPDATED', 'Marks Updated'
        NO_CHANGE = 'NO_CHANGE', 'Verified (No Change)'

    attempt = models.ForeignKey(ExamAttempt, on_delete=models.CASCADE, related_name='revaluation_requests')
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    revised_score = models.DecimalField(max_digits=6, decimal_places=2, blank=True, null=True)
    reviewer_remarks = models.TextField(blank=True, null=True)
    requested_at = models.DateTimeField(auto_now_add=True)
