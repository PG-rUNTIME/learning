/** Shapes returned by the backend API (see the backend's /docs). */

export type Me = {
  id: string;
  phone: string | null;
  email: string | null;
  avatar_url: string | null;
  name: string | null;
  language: string;
  plan_expires_at: string | null;
  is_admin: boolean;
  has_password: boolean;
  has_google: boolean;
  email_verified: boolean;
};

export type Topic = {
  id: string;
  label: string;
  questions: number;
};

export type Question = {
  id: string;
  text: string;
  image_url: string | null;
  options: string[];
  topic: string;
  format?: 'sign' | 'scenario' | 'text' | null;
};

export type QuizMode = 'practice' | 'mock' | 'review' | 'section' | 'final';

export type QuizSession = {
  id: string;
  mode: QuizMode;
  topic: string | null;
  scope?: string | null;
  total: number;
  answered: number;
  score: number | null;
  started_at: string;
  expires_at: string | null;
  finished_at: string | null;
  passed: boolean | null;
  current_question: Question | null;
};

export type AnswerResult = {
  correct: boolean | null;
  correct_index: number | null;
  explanation: string | null;
  rule?: Rule | null;
  finished: boolean;
  next_question: Question | null;
};

export type QuizResults = {
  score: number;
  total: number;
  passed: boolean | null;
  pass_mark: number | null;
  mode?: QuizMode;
  scope?: string | null;
  by_topic: { topic: string; label: string; correct: number; total: number }[];
  questions: (Question & {
    chosen_index: number | null;
    correct_index: number;
    correct: boolean;
    explanation: string | null;
    rule?: Rule | null;
    lesson_id?: string | null;
  })[];
};

export type Progress = {
  answered: number;
  correct: number;
  accuracy: number | null;
  questions_seen: number;
  questions_available: number;
  currently_correct: number;
  by_topic: { topic: string; label: string; answered: number; correct: number; accuracy: number | null }[];
  weakest_topic: string | null;
  mock_tests: { id: string; score: number; total: number; passed: boolean | null; finished_at: string }[];
  ready_for_test: boolean;
};

export type Usage = {
  has_pass: boolean;
  plan_expires_at: string | null;
  questions_today: number;
  questions_limit: number | null;
  tutor_today: number;
  tutor_limit: number | null;
  mock_tests_used: number;
  mock_tests_limit: number | null;
};

export type TutorReply = {
  answer: string;
  status: 'answered' | 'off_topic' | 'not_found' | 'error';
  sources: { section: string | null; page: number | null; source: string; excerpt: string; score: number }[];
  message_id: string | null;
};

export type QuizListItem = {
  id: string;
  mode: QuizMode;
  topic: string | null;
  score: number;
  total: number;
  passed: boolean | null;
  started_at: string;
  finished_at: string | null;
};

export type AdminQuestion = {
  id: string;
  test_number: number | null;
  topic: string;
  text: string;
  image_path: string | null;
  options: string[];
  answer_index: number | null;
  explanation: string | null;
  status: 'active' | 'draft' | 'retired';
  needs_review: boolean;
  review_notes: string[];
  duplicate_of: string | null;
  image_url: string | null;
  format?: string | null;
  lesson_id?: string | null;
  grounded_explanation?: string | null;
  grounded_quote?: string | null;
  grounded_section?: string | null;
};

export type AdminStats = {
  users: number;
  users_with_pass: number;
  questions_active: number;
  questions_draft: number;
  quizzes: number;
  tutor_messages: number;
  ai_cost_usd: number;
  knowledge_chunks: number;
  payments_paid: number;
};

export type ApiError = { error: { code: string; message: string; request_id?: string } };

// ---------------------------------------------------------------------- course
export type SignRef = { id: string; code: string | null; name: string; image_url: string | null };

export type Scene =
  | ({ type: 'title'; heading: string; subheading?: string } & SceneBase)
  | ({ type: 'points'; heading: string; items: { icon: string; text: string }[] } & SceneBase)
  | ({ type: 'rule'; quote: string; section: string } & SceneBase)
  | ({ type: 'dodont'; heading: string; do: string[]; dont: string[] } & SceneBase)
  | ({ type: 'number'; value: string; unit?: string; caption: string } & SceneBase)
  | ({ type: 'signs'; heading: string; signs: SignRef[] } & SceneBase)
  | ({
      type: 'scenario';
      preset: string;
      caption?: string;
      beats?: { at: number; text: string; tone: 'good' | 'bad' | 'info' }[];
      weather?: 'day' | 'dusk' | 'rain' | 'night';
      rotated?: boolean;
    } & SceneBase)
  | ({ type: 'recap'; items: string[] } & SceneBase)
  | ({ type: 'question'; question: string; options: string[]; answer_index: number; reveal_narration: string } & SceneBase)
  | ({
      type: 'exam';
      question_id: string;
      question: { text: string; image_url: string | null; options: string[]; answer_index: number };
    } & SceneBase)
  | ({ type: 'sign_focus'; sign: SignRef; facts: string[] } & SceneBase)
  | ({ type: 'steps'; heading: string; steps: string[] } & SceneBase)
  | ({
      type: 'compare';
      heading: string;
      wrong: { title: string; text: string };
      right: { title: string; text: string };
    } & SceneBase);

type SceneBase = {
  narration: string;
  audio_url?: string;
  duration?: number;
  reveal_audio_url?: string;
  reveal_duration?: number;
};

export type Check = { question: string; options: string[]; answer_index: number; why: string; section: string };
export type Flashcard = { front: string; back: string; sign: SignRef | null };

export type LessonFull = {
  id: string;
  title: string;
  summary: string | null;
  module: { id: string; title: string };
  sections: string[];
  scenes: Scene[];
  checks: Check[];
  flashcards: Flashcard[];
  seconds: number;
  question_pause?: number;
  questions: number;
  completed: boolean;
  previous: { id: string; title: string } | null;
  next: { id: string; title: string } | null;
};

export type LessonItem = {
  id: string;
  title: string;
  summary: string | null;
  minutes: number;
  completed: boolean;
  questions: number;
  check_score: number | null;
  check_total: number | null;
};

export type FinalExamStatus = {
  unlocked: boolean;
  needs: string[];
  lessons_done: number;
  lessons_total: number;
  mocks_passed: number;
  passed: boolean;
  best: { session_id: string; score: number; total: number; finished_at: string } | null;
};

export type Course = {
  modules: {
    id: string;
    title: string;
    summary: string | null;
    position: number;
    locked: boolean;
    lessons: LessonItem[];
    completed: number;
    questions: number;
  }[];
  completed: number;
  total: number;
  next_lesson: { id: string; title: string; module: string } | null;
  final_exam: FinalExamStatus;
};

export type RoadSign = { id: string; code: string | null; name: string; kind: string; image_url: string | null };

export type PlanItem = {
  kind: 'lesson' | 'mock' | 'final' | 'review';
  title: string;
  minutes: number;
  lesson_id?: string;
  module?: string;
  locked?: boolean;
};
export type Plan =
  | { has_plan: false }
  | {
      has_plan: true;
      test_date: string;
      daily_minutes: number;
      days_left: number;
      lessons_left: number;
      needed_minutes_per_day: number;
      behind: boolean;
      today: { date: string; items: PlanItem[]; minutes: number } | null;
      days: { date: string; items: PlanItem[]; minutes: number }[];
    };

export type QuestionFormat = { id: 'sign' | 'scenario' | 'text'; label: string; questions: number };
export type Rule = { quote: string; section: string | null };
