package com.sense2act.backend.execution;

import com.sense2act.backend.config.AppProperties;
import com.sense2act.backend.domain.document.*;
import com.sense2act.backend.domain.investigation.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import java.nio.file.*;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class UndatedDocumentEvidenceTest {
    @TempDir Path directory;
    @Test void registeredSnapshotKeepsUnknownPublicationDate() throws Exception {
        var docs=mock(DocumentMapper.class);
        var investigations=mock(InvestigationMapper.class);
        var evidences=mock(EvidenceMapper.class);
        var inv=new Investigation(); inv.setStatus("investigating");
        when(investigations.lockById("inv")).thenReturn(inv);
        var doc=new Document(); doc.setId("doc"); doc.setTitle("Living documentation");
        doc.setUrl("https://example.org/document"); doc.setSnapshotKey("snapshot"); doc.setContentHash("a".repeat(64));
        Files.writeString(directory.resolve("snapshot"), "Observed contents");
        when(docs.selectById("doc")).thenReturn(doc);
        doAnswer(call -> { Evidence e=call.getArgument(0); when(evidences.selectById(e.getId())).thenReturn(e); return 1; }).when(evidences).insert(any(Evidence.class));
        var properties=new AppProperties(null,null,directory.toString(),null,null,null,null,null,null,null);
        var service=new EvidenceService(evidences,investigations,docs,properties);
        var result=service.register("inv","web","doc",null,null,"Observed contents",null);
        assertNull(result.publishedAt());
        assertEquals("doc",result.docId());
        assertEquals("snapshot",result.snapshotKey());
        doc.setSnapshotKey(null);doc.setContentText("<script>not executable</script> Collected extract");
        var extracted=service.register("inv","web","doc",null,null,"Collected extract",null);
        assertNull(extracted.publishedAt());
        assertTrue(Files.readString(directory.resolve(extracted.snapshotKey())).contains("&lt;script&gt;"));
        assertTrue(extracted.snapshotKey().startsWith("ev_"));
    }
}
