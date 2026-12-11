package com.sense2act.backend.api;

import com.sense2act.backend.common.ApiResponse;
import com.sense2act.backend.domain.user.User;
import com.sense2act.backend.domain.user.UserService;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import java.util.List;

/** 当前用户信息。 */
@RestController
@RequestMapping("/api/v1/users")
public class UserController {

    private final UserService userService;

    public UserController(UserService userService) {
        this.userService = userService;
    }

    @GetMapping("/me")
    public ApiResponse<AuthController.UserInfo> me(@AuthenticationPrincipal Jwt jwt) {
        User user = userService.requireById(jwt.getSubject());
        return ApiResponse.ok(AuthController.toUserInfo(user));
    }

    @GetMapping("/assignees")
    public ApiResponse<List<UserService.AssigneeOption>> assignees() {
        return ApiResponse.ok(userService.assignees());
    }
}
