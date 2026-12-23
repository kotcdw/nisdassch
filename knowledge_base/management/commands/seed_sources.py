"""Register the curated upstream sources SIONAI will pull from.

Running this is idempotent — safe to re-run after every pull.

    python manage.py seed_sources
"""
from django.core.management.base import BaseCommand

from knowledge_base.models import Source


# Every source here is CC-licensed, public-domain or an official government
# publication — all free, redistributable and legal to index for school use.
SOURCES = [
    # ─── Ghana official educational bodies ──────────────────────────────────
    {'slug': 'nacca',   'name': 'NaCCa — National Council for Curriculum and Assessment', 'home_url': 'https://nacca.gov.gh/',   'weight': 100, 'description': 'Official KG, Primary CCP, JHS CCP and SHS SBC curriculum documents.'},
    {'slug': 'ges',     'name': 'GES — Ghana Education Service',                            'home_url': 'https://ges.gov.gh/',     'weight': 95,  'description': 'Circulars, regulations and policy from the Ghana Education Service.'},
    {'slug': 'moe-gh',  'name': 'Ministry of Education — Ghana',                            'home_url': 'https://moe.gov.gh/',     'weight': 90,  'description': 'National education strategy, acts and reports.'},
    {'slug': 'waec',    'name': 'WAEC Ghana',                                               'home_url': 'https://waecgh.org/',     'weight': 85,  'description': 'BECE and WASSCE syllabi, past-question guidance.'},
    {'slug': 'nscs',    'name': 'National Schools Inspectorate Authority',                  'home_url': 'https://nsia.gov.gh/',    'weight': 70,  'description': 'School inspection frameworks and quality standards.'},
    {'slug': 'notce',   'name': 'National Teaching Council',                                'home_url': 'https://ntc.gov.gh/',     'weight': 70,  'description': 'Teaching standards and licensing policy.'},
    {'slug': 'nabptex', 'name': 'NABPTEX — Technical examinations',                         'home_url': 'https://nabptex.gov.gh/', 'weight': 65,  'description': 'Technical and vocational assessment.'},

    # ─── Global open educational resources (all CC / public-domain) ─────────
    {'slug': 'wikipedia', 'name': 'Wikipedia',                 'home_url': 'https://en.wikipedia.org/', 'weight': 60, 'description': 'Encyclopedia articles; CC BY-SA.'},
    {'slug': 'wikibooks', 'name': 'Wikibooks',                 'home_url': 'https://en.wikibooks.org/', 'weight': 65, 'description': 'Open textbooks; CC BY-SA.'},
    {'slug': 'wikiversity','name': 'Wikiversity',              'home_url': 'https://en.wikiversity.org/','weight': 60, 'description': 'Learning resources; CC BY-SA.'},
    {'slug': 'wiktionary','name': 'Wiktionary',                'home_url': 'https://en.wiktionary.org/','weight': 55, 'description': 'Dictionary and word definitions.'},
    {'slug': 'wikiquote', 'name': 'Wikiquote',                 'home_url': 'https://en.wikiquote.org/', 'weight': 50, 'description': 'Verified quotations.'},
    {'slug': 'wikinews',  'name': 'Wikinews',                  'home_url': 'https://en.wikinews.org/',  'weight': 45, 'description': 'News articles under CC.'},

    {'slug': 'openstax',    'name': 'OpenStax',                 'home_url': 'https://openstax.org/',           'weight': 80, 'description': 'Free peer-reviewed textbooks (CC BY).'},
    {'slug': 'ck12',        'name': 'CK-12 Foundation',          'home_url': 'https://www.ck12.org/',           'weight': 75, 'description': 'Free K-12 textbooks (CC BY-NC).'},
    {'slug': 'siyavula',    'name': 'Siyavula Textbooks',        'home_url': 'https://www.siyavula.com/',       'weight': 75, 'description': 'South African open textbooks (CC BY).'},
    {'slug': 'african-sb',  'name': 'African Storybook',         'home_url': 'https://www.africanstorybook.org/','weight': 70, 'description': 'Free local-language storybooks.'},
    {'slug': 'mit-ocw',     'name': 'MIT OpenCourseWare',        'home_url': 'https://ocw.mit.edu/',            'weight': 70, 'description': 'Open MIT course materials (CC BY-NC-SA).'},
    {'slug': 'khan-academy','name': 'Khan Academy',              'home_url': 'https://www.khanacademy.org/',    'weight': 70, 'description': 'Free lessons and practice (publicly indexed).'},
    {'slug': 'oer-commons', 'name': 'OER Commons',               'home_url': 'https://oercommons.org/',         'weight': 65, 'description': 'Aggregator of open educational resources.'},
    {'slug': 'phet',        'name': 'PhET Simulations (U. Colorado)','home_url': 'https://phet.colorado.edu/',  'weight': 65, 'description': 'Free interactive science/maths simulations.'},
    {'slug': 'gutenberg',   'name': 'Project Gutenberg',         'home_url': 'https://www.gutenberg.org/',      'weight': 55, 'description': 'Public-domain classic books.'},
    {'slug': 'openverse',   'name': 'Openverse',                 'home_url': 'https://openverse.org/',          'weight': 60, 'description': 'Aggregated CC-licensed media.'},

    {'slug': 'unesco',      'name': 'UNESCO Education',          'home_url': 'https://www.unesco.org/en/education','weight': 70, 'description': 'International education standards.'},
    {'slug': 'nasa',        'name': 'NASA',                      'home_url': 'https://www.nasa.gov/',           'weight': 60, 'description': 'Public-domain space and science material.'},
    {'slug': 'noaa',        'name': 'NOAA',                      'home_url': 'https://www.noaa.gov/',           'weight': 55, 'description': 'Weather, climate and earth-science content.'},

    # ─── Africa-specific open sources ───────────────────────────────────────
    {'slug': 'avu',         'name': 'African Virtual University OER','home_url': 'https://oer.avu.org/',        'weight': 70, 'description': 'University-level OER across Africa.'},
    {'slug': 'africa-check','name': 'Africa Check',              'home_url': 'https://africacheck.org/',        'weight': 60, 'description': 'Fact-checking on African topics.'},
    {'slug': 'ghana-stats', 'name': 'Ghana Statistical Service',  'home_url': 'https://statsghana.gov.gh/',      'weight': 55, 'description': 'Official statistics for Ghana.'},
]


class Command(BaseCommand):
    help = 'Register the curated upstream sources for SIONAI brain.'

    def handle(self, *args, **opts):
        created, updated = 0, 0
        for cfg in SOURCES:
            src, was_created = Source.objects.update_or_create(
                slug=cfg['slug'],
                defaults={
                    'name': cfg['name'], 'home_url': cfg['home_url'],
                    'description': cfg.get('description', ''),
                    'weight': cfg.get('weight', 50),
                    'audience': cfg.get('audience', 'everyone'),
                    'is_active': True,
                },
            )
            if was_created:
                created += 1
                self.stdout.write(self.style.SUCCESS(f'  + {src.name}'))
            else:
                updated += 1
        self.stdout.write(self.style.SUCCESS(
            f'Done. {created} new sources, {updated} already registered. '
            f'Total active sources: {Source.objects.filter(is_active=True).count()}.'
        ))
