from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = []

    operations = [
        # Enable pgvector — one-off, idempotent.
        migrations.RunSQL(
            'CREATE EXTENSION IF NOT EXISTS vector;',
            reverse_sql=migrations.RunSQL.noop,
        ),

        migrations.CreateModel(
            name='Source',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=140, unique=True)),
                ('slug', models.SlugField(max_length=80, unique=True)),
                ('home_url', models.URLField(blank=True)),
                ('description', models.TextField(blank=True)),
                ('weight', models.PositiveSmallIntegerField(default=50)),
                ('audience', models.CharField(
                    choices=[('everyone', 'Everyone'), ('staff_only', 'Staff only'),
                             ('teachers_only', 'Teachers only')],
                    default='everyone', max_length=20,
                )),
                ('is_active', models.BooleanField(default=True)),
                ('last_synced_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={'ordering': ['-weight', 'name']},
        ),

        migrations.CreateModel(
            name='Document',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=300)),
                ('url', models.URLField(max_length=1000)),
                ('level', models.CharField(blank=True, max_length=20)),
                ('subject', models.CharField(blank=True, max_length=80)),
                ('language', models.CharField(default='en', max_length=10)),
                ('license', models.CharField(blank=True, max_length=80)),
                ('content_hash', models.CharField(blank=True, db_index=True, max_length=64)),
                ('fetched_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('source', models.ForeignKey(
                    on_delete=models.deletion.CASCADE,
                    related_name='documents', to='knowledge_base.source',
                )),
            ],
            options={},
        ),

        migrations.AddIndex(
            model_name='document',
            index=models.Index(fields=['level', 'subject'], name='kb_doc_lvl_subj_idx'),
        ),
        migrations.AddIndex(
            model_name='document',
            index=models.Index(fields=['source', 'content_hash'], name='kb_doc_src_hash_idx'),
        ),
        migrations.AddConstraint(
            model_name='document',
            constraint=models.UniqueConstraint(fields=['source', 'url'], name='kb_doc_source_url_uniq'),
        ),

        migrations.CreateModel(
            name='Chunk',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('ordinal', models.PositiveIntegerField()),
                ('text', models.TextField()),
                ('token_count', models.PositiveIntegerField(default=0)),
                ('document', models.ForeignKey(
                    on_delete=models.deletion.CASCADE,
                    related_name='chunks', to='knowledge_base.document',
                )),
            ],
            options={'ordering': ['document', 'ordinal']},
        ),
        migrations.AddIndex(
            model_name='chunk',
            index=models.Index(fields=['document', 'ordinal'], name='kb_chunk_doc_ord_idx'),
        ),
        migrations.AddConstraint(
            model_name='chunk',
            constraint=models.UniqueConstraint(fields=['document', 'ordinal'], name='kb_chunk_doc_ord_uniq'),
        ),

        # Add the pgvector embedding column + HNSW index — hand-rolled so we
        # don't need the django-pgvector extra dependency. 384 dims matches
        # the sentence-transformers all-MiniLM-L6-v2 model.
        migrations.RunSQL(
            sql=[
                "ALTER TABLE knowledge_base_chunk ADD COLUMN embedding vector(384);",
                # HNSW index — faster than ivfflat on small-to-medium corpora
                # and does not need a REINDEX after INSERTs.
                "CREATE INDEX kb_chunk_embedding_hnsw ON knowledge_base_chunk "
                "USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);",
            ],
            reverse_sql=[
                "DROP INDEX IF EXISTS kb_chunk_embedding_hnsw;",
                "ALTER TABLE knowledge_base_chunk DROP COLUMN IF EXISTS embedding;",
            ],
        ),
    ]
