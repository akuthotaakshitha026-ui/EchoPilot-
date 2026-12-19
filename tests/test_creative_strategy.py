import unittest

import creative_strategy
from hindsight_service import RecalledMemory


class CreativeStrategyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = {
            "name": "Northstar Coffee",
            "industry": "Food and beverage",
            "description": "A neighbourhood coffee roaster.",
            "brand_voice": "Warm, curious, and straightforward.",
            "target_audience": "Local coffee drinkers.",
            "marketing_goals": "Grow seasonal drink sales.",
        }

    def test_reflect_context_uses_only_selected_client_and_recalled_feedback(self) -> None:
        memories = [
            RecalledMemory(
                memory_type="experience",
                text="Marketers learned customers saved the warm roasting-process carousel.",
            )
        ]
        context = creative_strategy.build_reflect_context(
            self.client,
            "Autumn blend",
            "Increase trial of the new blend",
            "Instagram",
            "Carousel",
            memories,
        )

        self.assertIn("Northstar Coffee", context)
        self.assertIn("Instagram", context)
        self.assertIn("saved the warm roasting-process carousel", context)
        self.assertNotIn("another client", context)
        self.assertNotIn("no relevant campaign", context)

    def test_reflect_context_explains_profile_only_fallback_without_memories(self) -> None:
        context = creative_strategy.build_reflect_context(
            self.client,
            "Autumn blend",
            "Increase trial",
            "Instagram",
            "Carousel",
            [],
        )

        self.assertIn(
            "no relevant campaign or feedback memories", context.casefold()
        )
        self.assertIn("client profile above only", context)
        self.assertIn("Northstar Coffee", context)

    def test_creative_output_requires_three_complete_distinct_concepts(self) -> None:
        fields = {
            "title": "Warm origin story",
            "suggested_background": "Roastery counter",
            "color_palette": "Cream and amber",
            "visual_style": "Natural editorial photography",
            "subject": "Barista preparing coffee",
            "composition_layout": "Subject to the right, clear space on left",
            "headline": "Meet your new autumn ritual",
            "image_prompt": "Editorial coffee campaign image, warm natural light.",
            "learning_explanation": "Builds on recalled interest in process content.",
        }
        concepts = [
            {**fields, "title": f"Concept {number}"}
            for number in range(1, 4)
        ]

        parsed = creative_strategy.parse_creative_output({"concepts": concepts})

        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0].image_prompt, fields["image_prompt"])
        with self.assertRaises(ValueError):
            creative_strategy.parse_creative_output({"concepts": concepts[:2]})

    def test_copy_prompt_markup_escapes_prompt_content(self) -> None:
        markup = creative_strategy.copy_prompt_markup(
            'Editorial image </button><script>alert("x")</script>',
            "probe-1",
        )

        self.assertIn("Copy Prompt", markup)
        self.assertIn("&lt;/button&gt;", markup)
        self.assertIn("&lt;script&gt;", markup)
        self.assertIn("navigator.clipboard.writeText(text)", markup)


if __name__ == "__main__":
    unittest.main()
