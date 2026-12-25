from django.db import migrations


def install_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("""
        CREATE OR REPLACE FUNCTION worksphere_prevent_audit_mutation() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND current_setting('worksphere.audit_retention_prune', true) = 'on' THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'Audit events are append-only; use the configured retention command to prune.';
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER worksphere_audit_event_append_only
        BEFORE UPDATE OR DELETE ON audit_auditevent
        FOR EACH ROW EXECUTE FUNCTION worksphere_prevent_audit_mutation();
    """)


def remove_guard(apps, schema_editor):
    if schema_editor.connection.vendor != "postgresql":
        return
    schema_editor.execute("DROP TRIGGER IF EXISTS worksphere_audit_event_append_only ON audit_auditevent;")
    schema_editor.execute("DROP FUNCTION IF EXISTS worksphere_prevent_audit_mutation();")


class Migration(migrations.Migration):
    dependencies = [("audit", "0002_auditretentionpolicy")]
    operations = [migrations.RunPython(install_guard, remove_guard)]
