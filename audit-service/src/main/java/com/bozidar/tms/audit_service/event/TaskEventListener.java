package com.bozidar.tms.audit_service.event;

import com.bozidar.tms.audit_service.audit.AuditLogService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

@Component
@Profile("!dapr")
@RequiredArgsConstructor
@Slf4j
public class TaskEventListener {

    private final AuditLogService auditLogService;

    @RabbitListener(queues = "${app.rabbitmq.queue}")
    public void onTaskEvent(TaskEvent event) {
        log.info("Received task event: type={}, taskId={}", event.eventType(), event.taskId());

        auditLogService.recordEvent(event);
    }
}
