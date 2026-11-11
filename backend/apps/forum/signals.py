from django.dispatch import Signal

post_created = Signal()  # post
comment_created = Signal()  # comment
post_became_popular = Signal()  # post
answer_accepted = Signal()  # post, comment
content_removed = Signal()  # kind ("post"|"comment"), obj, violation (bool)
report_confirmed = Signal()  # report
