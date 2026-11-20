package com.bozidar.tms.notification_service.event;

import com.bozidar.tms.notification_service.notification.NotificationService;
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

    private final NotificationService notificationService;

    @RabbitListener(queues = "${app.rabbitmq.queue}")
    public void onTaskEvent(TaskEvent event) {
        log.info("Received task event: type={}, taskId={}", event.eventType(), event.taskId());

        switch (event.eventType()) {
            case TASK_CREATED, ASSIGNEE_CHANGED -> notificationService.handleTaskAssigned(event);
            default -> {
            }
        }
    }
}
