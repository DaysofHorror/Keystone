"""Quote of the day - short, positive, original lines and old proverbs."""
import datetime

QUOTES = [
    "Small steps every day still add up to a long way.",
    "Build the thing you wish existed.",
    "Calm seas never made a skilled sailor.",
    "Every expert was once a beginner with a stubborn streak.",
    "Today is a good day to make something.",
    "The best time to plant a tree was years ago. The next best time is now.",
    "Curiosity is the engine. Patience is the fuel.",
    "Finish one small thing and the big things get lighter.",
    "A quiet mind hears the best ideas.",
    "Progress, not perfection.",
    "Make it work, then make it beautiful.",
    "The mountain is climbed one step at a time.",
    "You don't need permission to be creative.",
    "Rest is part of the work.",
    "Bugs are just puzzles that haven't been solved yet.",
    "What you make today, you'll smile about tomorrow.",
    "Still waters run deep.",
    "Every keystone holds an arch together. Be someone's keystone.",
    "A little kindness goes a long way.",
    "Tidy desk, clear head, fresh start.",
    "Fall seven times, stand up eight.",
    "The light at the end of the tunnel is usually a good idea.",
    "Learn something small today.",
    "Good things take the time they take.",
    "Your future self will thank you for starting.",
    "Simple is hard. Simple is worth it.",
    "Enjoy the view on the way up.",
    "Done is a beautiful word.",
    "There is always something to be grateful for.",
    "Create more than you consume.",
    "Slow progress is still progress.",
]


def today():
    return QUOTES[datetime.date.today().toordinal() % len(QUOTES)]
