/**
 * Публичные данные сервиса: контакты и тарифы. Меняются в одном месте.
 *
 * Контакты и цены — заготовки: замените их своими перед запуском. Оплата пока не подключена,
 * платные тарифы оформляются через форму на странице «Контакты».
 */
export const SITE = {
  supportEmail: "support@motionclips.ai",
  telegram: "motionclips_support",
  /** Бонус за приглашённого друга показывается из ответа API; это значение — для гостей. */
  referralBonusCredits: 300,
};

export type PlanId = "free" | "start" | "creator" | "pro";

export interface Plan {
  id: PlanId;
  /** Цена в рублях за месяц при помесячной оплате. */
  priceMonthly: number;
  /** Минут исходного видео в месяц (для бесплатного — разово при регистрации). */
  minutes: number;
  popular?: boolean;
  features: string[];
}

/** Скидка при оплате за год. */
export const YEARLY_DISCOUNT = 0.2;

export const PLANS: Plan[] = [
  {
    id: "free",
    priceMonthly: 0,
    minutes: 30,
    features: ["plan.f.clips", "plan.f.captions", "plan.f.cuts", "plan.f.export720"],
  },
  {
    id: "start",
    priceMonthly: 490,
    minutes: 120,
    features: ["plan.f.clips", "plan.f.captions", "plan.f.cuts", "plan.f.callouts", "plan.f.export1080"],
  },
  {
    id: "creator",
    priceMonthly: 1490,
    minutes: 600,
    popular: true,
    features: [
      "plan.f.clips",
      "plan.f.captions",
      "plan.f.cuts",
      "plan.f.callouts",
      "plan.f.export1080",
      "plan.f.zip",
      "plan.f.brand",
    ],
  },
  {
    id: "pro",
    priceMonthly: 3990,
    minutes: 2000,
    features: [
      "plan.f.clips",
      "plan.f.captions",
      "plan.f.cuts",
      "plan.f.callouts",
      "plan.f.export1080",
      "plan.f.zip",
      "plan.f.brand",
      "plan.f.priority",
    ],
  },
];

export const formatRub = (value: number) =>
  `${new Intl.NumberFormat("ru-RU").format(Math.round(value))} ₽`;
