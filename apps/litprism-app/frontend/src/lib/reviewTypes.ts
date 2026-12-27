import type { ReviewType } from '@/lib/types'

export const REVIEW_TYPES: { value: ReviewType; label: string; blurb: string }[] = [
  {
    value: 'systematic',
    label: 'Systematic review',
    blurb: 'Answer a focused question by finding and screening all the relevant studies.',
  },
  {
    value: 'scoping',
    label: 'Scoping review',
    blurb: 'Map what research exists on a broad topic, without judging study quality.',
  },
  {
    value: 'rapid',
    label: 'Rapid review',
    blurb: 'A systematic review with shortcuts, when you need an answer quickly.',
  },
  {
    value: 'literature',
    label: 'Literature review',
    blurb: 'A narrative overview of a topic. Less strict than a systematic review.',
  },
  {
    value: 'state_of_art',
    label: 'State-of-the-art review',
    blurb: 'Summarise the most recent work in a fast-moving area.',
  },
]

export const REVIEW_TYPE_LABELS: Record<ReviewType, string> = {
  systematic: 'Systematic',
  scoping: 'Scoping',
  rapid: 'Rapid',
  literature: 'Literature',
  state_of_art: 'State of the art',
}

/** Review types where a PICO question is the normal starting point. */
export const PICO_REVIEW_TYPES: ReviewType[] = ['systematic', 'rapid']
