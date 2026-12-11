package com.sense2act.backend.execution;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.sense2act.backend.common.BusinessException;
import com.sense2act.backend.domain.document.Document;
import com.sense2act.backend.domain.document.DocumentMapper;
import com.sense2act.backend.domain.investigation.InvestigationService;
import org.junit.jupiter.api.Test;
import java.util.Collections;
import java.util.List;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class InvestigationMaterialsTest {
    @Test void rejectsMissingOrOversizedSupportingMaterialBeforeCreatingInvestigation() {
        var documents = mock(DocumentMapper.class);
        var primary = new Document();
        primary.setId("primary");
        when(documents.selectById("primary")).thenReturn(primary);
        var service = new InvestigationService(null,null,null,null,null,documents,null,null,null,null,null,null,new ObjectMapper());
        assertThrows(BusinessException.class, () -> service.createUserRequest("owner",
            new InvestigationService.UserRequest("subject","question","","primary",List.of("missing"))));
        assertThrows(BusinessException.class, () -> service.createUserRequest("owner",
            new InvestigationService.UserRequest("subject","question","","primary",Collections.nCopies(13,"extra"))));
    }

    @Test void oldRequestContractStillDecodes() throws Exception {
        var request = new ObjectMapper().readValue("{\"subject\":\"subject\",\"question\":\"question\",\"document_id\":\"primary\"}",
            InvestigationService.UserRequest.class);
        assertEquals("primary", request.document_id());
        assertNull(request.supporting_document_ids());
        assertTrue(new InvestigationService.UserRequest("subject","question","","primary").supporting_document_ids().isEmpty());
    }
}
